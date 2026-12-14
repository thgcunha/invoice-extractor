"""Entrada do painel Streamlit, que consulta a aplicação por HTTP."""

from __future__ import annotations

import csv
import os
from datetime import date
from decimal import Decimal
from io import StringIO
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
        with st.spinner("Processando o lote..."):
            results = upload_response.validate_json(
                client.post("/api/documents/upload", files=parts, timeout=60)
                .raise_for_status()
                .content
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
    totals = stats.total_amount_by_currency
    primary_currency = "BRL" if "BRL" in totals else next(iter(sorted(totals)), None)
    total, processed, failed, amount = st.columns([1, 1, 1, 1.4])
    total.metric("Documentos", stats.total_documents, border=True)
    processed.metric("Processados", stats.by_status.get(DocumentStatus.PROCESSED, 0), border=True)
    failed.metric("Falhas", stats.by_status.get(DocumentStatus.FAILED, 0), border=True)
    if primary_currency is None:
        amount.metric("Total identificado", "—", border=True)
    else:
        value = format_money(totals[primary_currency])
        amount.metric(
            f"Total em {primary_currency}",
            f"R$ {value}" if primary_currency == "BRL" else value,
            border=True,
        )

    if not stats.total_documents:
        st.info("Nenhum documento enviado. Use a aba Enviar arquivos para começar.")
        return

    formats, currencies = st.columns(2)
    with formats, st.container(border=True):
        st.subheader("Documentos por formato", anchor=False)
        for file_type, count in sorted(stats.by_type.items()):
            st.write(f"**{file_type.value.upper()}** · {count}")

    with currencies, st.container(border=True):
        st.subheader("Totais por moeda", anchor=False)
        if not totals:
            st.caption("Nenhum valor com moeda identificada.")
        for currency, value in sorted(totals.items()):
            st.write(f"**{currency}** · {format_money(value)}")


type HistoryRow = dict[str, int | str | date | None]


def history_csv(rows: list[HistoryRow]) -> bytes:
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]), delimiter=";")
    writer.writeheader()
    for row in rows:
        # Planilhas podem interpretar texto vindo do documento como fórmula.
        writer.writerow(
            {
                key: "'" + value
                if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
                else value
                for key, value in row.items()
            }
        )
    return buffer.getvalue().encode("utf-8-sig")


def render_history(client: httpx.Client) -> None:
    st.subheader("Histórico de processamento", anchor=False)
    filter_column, page_column = st.columns([3, 1])
    status = filter_column.selectbox("Filtrar por status", ("Todos", "Processados", "Falhas"))
    page = int(page_column.number_input("Página", min_value=1, max_value=4001, step=1))
    params: dict[str, str | int] = {"limit": LIST_PAGE_SIZE, "offset": (page - 1) * LIST_PAGE_SIZE}
    statuses = {"Processados": DocumentStatus.PROCESSED, "Falhas": DocumentStatus.FAILED}
    if status in statuses:
        params["status"] = statuses[status]

    records = list_response.validate_json(
        client.get("/api/documents", params=params).raise_for_status().content
    )
    if not records:
        st.info("Nenhum documento encontrado nesta página.")
        render_lookup(client)
        return
    rows: list[HistoryRow] = [
        {
            "ID": record.id,
            "Arquivo": record.source_filename,
            "Formato": record.source_type.value.upper(),
            "Status": "Processado" if record.status is DocumentStatus.PROCESSED else "Falha",
            "Número": record.document_number,
            "Emissão": record.issue_date.date() if record.issue_date is not None else None,
            "Valor": format_money(record.total_amount) if record.total_amount is not None else None,
            "Moeda": record.currency,
        }
        for record in records
    ]
    st.caption("Selecione uma linha para abrir os dados e os itens da fatura.")
    record_ids = "-".join(str(record.id) for record in records)
    selection = st.dataframe(
        rows,
        hide_index=True,
        column_config={"Emissão": st.column_config.DateColumn(format="DD/MM/YYYY")},
        placeholder="—",
        key=f"history-{status}-{page}-{record_ids}",
        on_select="rerun",
        selection_mode="single-row",
    )
    st.download_button(
        "Baixar esta página em CSV",
        data=history_csv(rows),
        file_name=f"faturas-pagina-{page}.csv",
        mime="text/csv",
        on_click="ignore",
    )
    if selection.selection.rows:
        render_detail(client, records[selection.selection.rows[0]].id)
    else:
        render_lookup(client)


def render_lookup(client: httpx.Client) -> None:
    with st.expander("Consultar detalhes por ID"):
        with st.form("detail"):
            document_id = int(st.number_input("ID do documento", min_value=1, step=1))
            submitted = st.form_submit_button("Buscar")
        if submitted:
            render_detail(client, document_id)


def render_detail(client: httpx.Client, document_id: int) -> None:
    try:
        response = client.get(f"/api/documents/{document_id}").raise_for_status()
        detail = DocumentDetailOut.model_validate_json(response.content)
    except (httpx.HTTPError, ValidationError) as exc:
        show_error(exc)
        return

    with st.container(border=True):
        st.subheader(f"Documento #{detail.id}", anchor=False)
        st.text(detail.source_filename)
        if detail.status is DocumentStatus.FAILED:
            st.warning(detail.error_message or "Falha de extração.")
        fields = [
            {"Campo": "Número", "Valor": detail.document_number},
            {"Campo": "Emitente", "Valor": detail.issuer_name},
            {"Campo": "Destinatário", "Valor": detail.recipient_name},
            {
                "Campo": "Emissão",
                "Valor": detail.issue_date.strftime("%d/%m/%Y") if detail.issue_date else None,
            },
            {
                "Campo": "Total",
                "Valor": (
                    f"{detail.currency or 'Moeda não identificada'} {format_money(detail.total_amount)}"
                    if detail.total_amount is not None
                    else None
                ),
            },
        ]
        st.dataframe(fields, hide_index=True, placeholder="—")

        if detail.line_items:
            st.markdown("**Itens extraídos**")
            st.dataframe(
                [
                    {
                        "Descrição": item.description,
                        "Quantidade": format(item.quantity.normalize(), "f").replace(".", ","),
                        "Preço unitário": format(item.unit_price.normalize(), "f").replace(
                            ".", ","
                        ),
                        "Total": format_money(item.total),
                    }
                    for item in detail.line_items
                ],
                hide_index=True,
            )
        else:
            st.caption("Nenhum item extraído.")
        with st.expander("Ver resposta da API"):
            st.json(detail.model_dump(mode="json"))


def main() -> None:
    st.set_page_config(page_title="Invoice Extractor", page_icon="🧾", layout="wide")
    st.title("Invoice Extractor", anchor=False)
    st.caption("Extraia e consulte dados de faturas XML e PDF.")
    try:
        with httpx.Client(base_url=API_BASE_URL, timeout=10) as client:
            client.get("/health").raise_for_status()
            overview, upload, history = st.tabs(["Visão geral", "Enviar arquivos", "Histórico"])
            with upload:
                render_upload(client)
            with overview:
                render_metrics(client)
            with history:
                render_history(client)
    except (httpx.HTTPError, ValidationError, ValueError) as exc:
        show_error(exc)


if __name__ == "__main__":
    main()
