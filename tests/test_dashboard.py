from functools import partial
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard" / "main.py"


def test_dashboard_starts_and_reads_api(monkeypatch: pytest.MonkeyPatch) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        responses = {
            "/health": {"status": "ok"},
            "/api/documents/stats": {
                "total_documents": 2,
                "total_amount_by_currency": {"BRL": "600.00"},
                "by_status": {"processed": 2},
                "by_type": {"xml": 1, "pdf": 1},
            },
            "/api/documents": [],
        }
        return httpx.Response(200, json=responses[request.url.path])

    client = partial(httpx.Client, transport=httpx.MockTransport(answer))
    monkeypatch.setattr(httpx, "Client", client)
    dashboard = AppTest.from_file(str(DASHBOARD)).run(timeout=20)

    assert not dashboard.exception
    assert not dashboard.error
    assert dashboard.title[0].value == "Invoice Extractor"
    assert [tab.label for tab in dashboard.tabs] == ["Visão geral", "Enviar arquivos", "Histórico"]
    assert dashboard.metric[0].label == "Documentos"
    assert dashboard.metric[0].value == "2"
    assert dashboard.metric[3].label == "Total em BRL"
    assert dashboard.metric[3].value == "R$ 600,00"
