from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app = create_app(
        Settings(database_url="sqlite+aiosqlite:///:memory:", max_upload_files=2, max_upload_mb=1)
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as test_client,
    ):
        yield test_client


async def test_health_and_swagger(client: AsyncClient) -> None:
    assert (await client.get("/health")).json() == {"status": "ok"}
    assert (await client.get("/docs")).status_code == 200


async def test_upload_list_detail_and_stats(client: AsyncClient) -> None:
    response = await client.post(
        "/api/documents/upload",
        files=[
            ("files", ("invoice.XML", (FIXTURES / "sample_invoice.xml").read_bytes())),
            ("files", ("invoice.pdf", (FIXTURES / "sample_invoice.pdf").read_bytes())),
        ],
    )
    assert response.status_code == 200, response.text
    results = response.json()
    assert [item["status"] for item in results] == ["processed", "processed"]
    assert len((await client.get("/api/documents", params={"limit": 1, "offset": 1})).json()) == 1
    assert (await client.get("/api/documents", params={"status": "failed"})).json() == []
    detail = (await client.get(f"/api/documents/{results[0]['document_id']}")).json()
    assert detail["document_number"] == "INV-2026-0001"
    assert detail["line_items"][0]["total"] == "300.00"
    stats = (await client.get("/api/documents/stats")).json()
    assert stats["total_documents"] == 2
    assert stats["total_amount_by_currency"] == {"BRL": "600.00"}


async def test_mixed_batch_records_failure_without_losing_valid_document(
    client: AsyncClient,
) -> None:
    response = await client.post(
        "/api/documents/upload",
        files=[
            ("files", ("invalid.xml", b"<bad>")),
            ("files", ("nfe.xml", (FIXTURES / "sample_nfe.xml").read_bytes())),
        ],
    )
    assert response.status_code == 200
    assert [item["status"] for item in response.json()] == ["failed", "processed"]
    assert len((await client.get("/api/documents", params={"status": "failed"})).json()) == 1


@pytest.mark.parametrize(
    ("files", "status"),
    [
        ([("files", ("test.txt", b"data"))], 415),
        ([("files", ("test.xml", b""))], 422),
        ([("files", ("test.xml", b"x" * (1024 * 1024 + 1)))], 413),
        ([("files", ("test.xml", b"x" * (4 * 1024 * 1024)))], 413),
        ([("files", ("test.xml", b"x"))] * 3, 422),
    ],
)
async def test_rejected_upload_leaves_no_rows(
    client: AsyncClient, files: list[tuple[str, tuple[str, bytes]]], status: int
) -> None:
    assert (await client.post("/api/documents/upload", files=files)).status_code == status
    assert (await client.get("/api/documents")).json() == []


@pytest.mark.parametrize(
    "params", [{"limit": 101}, {"limit": 0}, {"offset": -1}, {"status": "other"}]
)
async def test_list_rejects_invalid_filters(
    client: AsyncClient, params: dict[str, int | str]
) -> None:
    assert (await client.get("/api/documents", params=params)).status_code == 422


async def test_document_not_found(client: AsyncClient) -> None:
    assert (await client.get("/api/documents/1")).status_code == 404
