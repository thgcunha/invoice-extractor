"""Verifica os serviços do Compose com arquivos sintéticos por HTTP."""

import json
import os
from decimal import Decimal
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

API_URL = os.getenv("SMOKE_API_URL", "http://127.0.0.1:8000")
DASHBOARD_URL = os.getenv("SMOKE_DASHBOARD_URL", "http://127.0.0.1:8501")
FIXTURES = Path(__file__).parent / "fixtures"


def main() -> None:
    boundary = uuid4().hex
    parts: list[bytes] = []
    for filename in ("sample_invoice.xml", "sample_invoice.pdf"):
        header = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="files"; filename="{filename}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        )
        parts.extend((header.encode("ascii"), (FIXTURES / filename).read_bytes(), b"\r\n"))
    parts.append(f"--{boundary}--\r\n".encode("ascii"))
    request = Request(
        f"{API_URL}/api/documents/upload",
        data=b"".join(parts),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urlopen(request, timeout=30) as response:
        uploads = json.load(response)
    assert len(uploads) == 2
    for upload in uploads:
        assert upload["status"] == "processed", upload
        with urlopen(f"{API_URL}/api/documents/{upload['document_id']}", timeout=10) as response:
            detail = json.load(response)
        assert Decimal(detail["total_amount"]) == Decimal("300.00")
        assert len(detail["line_items"]) == 1
    with urlopen(f"{API_URL}/api/documents/stats", timeout=10) as response:
        stats = json.load(response)
    assert Decimal(stats["total_amount_by_currency"]["BRL"]) >= Decimal("600.00")
    with urlopen(f"{DASHBOARD_URL}/_stcore/health", timeout=10) as response:
        assert response.status == 200
    print("XML, PDF, detalhes, totais e disponibilidade do painel verificados.")


if __name__ == "__main__":
    main()
