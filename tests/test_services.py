from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.parsers.factory import build_default_registry
from app.schemas.documents import DocumentStatus
from app.services import DocumentProcessingService


async def test_service_persists_a_controlled_failure(engine: AsyncEngine) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    with TemporaryDirectory() as folder:
        path = Path(folder) / "invalid.xml"
        path.write_text("<Invoice>", encoding="utf-8")
        async with sessions.begin() as session:
            service = DocumentProcessingService(build_default_registry(), session)
            record = await service.process_file(path, path.name)
            assert record.id > 0
            assert record.status is DocumentStatus.FAILED
            assert record.error_message == "Não foi possível ler o XML."
        async with sessions() as session:
            persisted = await session.get(type(record), record.id)
            assert persisted is not None
            assert persisted.status is DocumentStatus.FAILED


@pytest.mark.parametrize("file", ["sample_invoice.xml", "sample_invoice.pdf"])
async def test_service_persists_document_with_items(engine: AsyncEngine, file: str) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    path = Path(__file__).parent / "fixtures" / file
    async with sessions.begin() as session:
        record = await DocumentProcessingService(build_default_registry(), session).process_file(
            path, file
        )
        assert record.id > 0
        assert record.status is DocumentStatus.PROCESSED
        assert len(record.line_items) == 1
        assert record.line_items[0].document_id == record.id
