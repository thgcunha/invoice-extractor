"""Painel Streamlit que consulta a aplicação exclusivamente por HTTP."""

from __future__ import annotations

import os
from decimal import Decimal
from typing import Any

import httpx
import streamlit as st
from pydantic import TypeAdapter, ValidationError

from app.schemas.documents import (
    DocumentDetailOut,
    DocumentRecordOut,
    DocumentStats,
    DocumentStatus,
    UploadResult,
)

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
LIST_PAGE_SIZE = 25
upload_response = TypeAdapter(list[UploadResult])
list_response = TypeAdapter(list[DocumentRecordOut])


def show_error(error: Exception) -> None:
    if isinstance(error, httpx.HTTPStatusError):
        try:
            payload: Any = error.response.json()
            detail = payload.get("detail") if isinstance(payload, dict) else None
        except ValueError:
            detail = None
        st.error(
            detail
            if isinstance(detail, str)
            else f"A API retornou HTTP {error.response.status_code}."
        )
    else:
        st.error("Não foi possível consultar a API. Verifique se ela está disponível.")


def render_upload(client: httpx.Client) -> None:
    with st.form("upload"):
        files = st.file_uploader(
            "Selecione faturas XML ou PDF", type=["xml", "pdf"], accept_multiple_files=True
        )
        submitted = st.form_submit_button("Processar documentos", type="primary")
    if not submitted:
        return
    if not files:
        st.warning("Selecione pelo menos um arquivo.")
        return
    try:
        parts = [("files", (file.name, file.getvalue(), file.type)) for file in files]
        results = upload_response.validate_json(
            client.post("/api/documents/upload", files=parts, timeout=60).raise_for_status().content
        )
    except (httpx.HTTPError, ValidationError) as exc:
        show_error(exc)
        return
    for result in results:
        if result.status is DocumentStatus.PROCESSED:
            st.success(f"{result.filename} processado · ID {result.document_id}")
        else:
            st.warning(f"{result.filename} · {result.error_message or 'Falha de extração.'}")


def format_money(amount: Decimal) -> str:
    return f"{amount:,.2f}".translate(str.maketrans(",.", ".,"))


def render_metrics(client: httpx.Client) -> None:
    stats = DocumentStats.model_validate_json(
        client.get("/api/documents/stats").raise_for_status().content
    )
    total, processed, failed = st.columns(3)
    total.metric("Documentos", stats.total_documents)
    processed.metric("Processados", stats.by_status.get(DocumentStatus.PROCESSED, 0))
    failed.metric("Falhas", stats.by_status.get(DocumentStatus.FAILED, 0))
    if stats.total_amount_by_currency:
        st.subheader("Totais por moeda")
        for currency, amount in sorted(stats.total_amount_by_currency.items()):
            st.write(f"**{currency}** {format_money(amount)}")
    if stats.by_type:
        st.bar_chart(
            [
                {"Formato": key.value.upper(), "Documentos": value}
                for key, value in stats.by_type.items()
            ],
            x="Formato",
            y="Documentos",
        )


def render_list(client: httpx.Client) -> None:
    st.subheader("Histórico de processamento")
    status = st.selectbox("Filtrar por status", ("Todos", "Processados", "Falhas"))
    page = int(st.number_input("Página", min_value=1, max_value=4001, step=1))
    params: dict[str, str | int] = {"limit": LIST_PAGE_SIZE, "offset": (page - 1) * LIST_PAGE_SIZE}
    statuses = {"Processados": DocumentStatus.PROCESSED, "Falhas": DocumentStatus.FAILED}
    if status in statuses:
        params["status"] = statuses[status]

    records = list_response.validate_json(
        client.get("/api/documents", params=params).raise_for_status().content
    )
    if not records:
        st.info("Nenhum documento encontrado nesta página.")
        return
    st.dataframe(
        [
            {
                "ID": record.id,
                "Arquivo": record.source_filename,
                "Formato": record.source_type.value.upper(),
                "Status": record.status.value,
                "Número": record.document_number,
                "Valor": format_money(record.total_amount)
                if record.total_amount is not None
                else None,
                "Moeda": record.currency,
            }
            for record in records
        ],
        hide_index=True,
    )


def render_detail(client: httpx.Client) -> None:
    with st.expander("Consultar detalhes por ID"):
        with st.form("detail"):
            document_id = int(st.number_input("ID do documento", min_value=1, step=1))
            submitted = st.form_submit_button("Buscar")
        if not submitted:
            return
        response = client.get(f"/api/documents/{document_id}").raise_for_status()
        detail = DocumentDetailOut.model_validate_json(response.content)
        st.json(detail.model_dump(mode="json"))


def main() -> None:
    st.set_page_config(page_title="Invoice Extractor", layout="wide")
    st.title("Invoice Extractor")
    st.caption("Extração de faturas XML e PDF com histórico e totais por moeda.")
    try:
        with httpx.Client(base_url=API_BASE_URL, timeout=10) as client:
            client.get("/health").raise_for_status()
            render_upload(client)
            render_metrics(client)
            render_list(client)
            render_detail(client)
    except (httpx.HTTPError, ValidationError, ValueError) as exc:
        show_error(exc)


if __name__ == "__main__":
    main()
