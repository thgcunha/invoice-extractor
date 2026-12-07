"""Extração de faturas PDF textuais com campos rotulados."""

import re
from decimal import Decimal
from pathlib import Path

import pdfplumber
from pdfminer.pdfdocument import PDFEncryptionError
from pdfminer.pdfparser import PDFSyntaxError
from pdfplumber.utils.exceptions import PdfminerException

from app.parsers.base import DocumentParser, ParserError
from app.parsers.values import money, parse_date, parse_decimal
from app.schemas.documents import DocumentType, ExtractedDocument, LineItem

_MAX_PAGES = 30
_LABELS = {
    "number": r"(?:invoice\s*(?:number|#)|fatura|número)",
    "date": r"(?:data(?: de emissão)?|issue date)",
    "issuer": r"(?:emitente|issuer)",
    "recipient": r"(?:destinatário|recipient)",
    "total": r"(?:total(?: geral)?|valor total|amount due)",
}


def labeled_value(text: str, field: str) -> str | None:
    match = re.search(rf"^[ \t]*{_LABELS[field]}[ \t]*:[ \t]*(\S[^\r\n]*)$", text, re.I | re.M)
    return match[1].strip() if match else None


def extract_table(table: list[list[str | None]]) -> list[LineItem]:
    if not table:
        return []
    columns = {(cell or "").strip().casefold(): index for index, cell in enumerate(table[0])}
    aliases = (
        ("descrição", "description"),
        ("quantidade", "quantity"),
        ("valor unitário", "unit price"),
        ("total", "amount"),
    )
    indices = [next((columns[key] for key in names if key in columns), -1) for names in aliases]
    if -1 in indices:
        return []

    items: list[LineItem] = []
    for row in table[1:]:
        if len(row) <= max(indices):
            continue
        description, count, price, total = (row[index] for index in indices)
        if not description or not description.strip():
            continue
        quantity = parse_decimal(count)
        unit_price = parse_decimal(price)
        line_total = parse_decimal(total)
        quantity = Decimal(1) if quantity is None else quantity
        unit_price = Decimal(0) if unit_price is None else unit_price
        items.append(
            LineItem(
                description=description,
                quantity=quantity,
                unit_price=unit_price,
                total=money(quantity * unit_price) if line_total is None else line_total,
            )
        )
    return items


class PDFDocumentParser(DocumentParser):
    extension = ".pdf"

    def parse(self, path: Path, filename: str) -> ExtractedDocument:
        try:
            with pdfplumber.open(path) as pdf:
                page_count = len(pdf.pages)
                if page_count > _MAX_PAGES:
                    raise ParserError(f"O PDF excede o limite de {_MAX_PAGES} páginas.")
                text = "\n".join(page.extract_text() or "" for page in pdf.pages)
                items = [
                    item
                    for page in pdf.pages
                    for table in page.extract_tables()
                    for item in extract_table(table)
                ]
        except (OSError, PDFSyntaxError, PDFEncryptionError, PdfminerException) as exc:
            raise ParserError(
                "Não foi possível ler o PDF. Verifique o formato e a proteção do arquivo."
            ) from exc

        if not text.strip():
            raise ParserError("O PDF não contém texto extraível.")
        raw_total = labeled_value(text, "total")
        total = parse_decimal(raw_total)
        if total is None and items:
            total = sum((item.total for item in items), start=Decimal(0))
        number = labeled_value(text, "number")
        if number is None and total is None:
            raise ParserError("O PDF não contém número, total ou itens reconhecíveis.")
        currency_text = raw_total or text
        currency = None
        for code, pattern in (
            ("BRL", r"R\$|\bBRL\b"),
            ("USD", r"US\$|\bUSD\b"),
            ("EUR", r"€|\bEUR\b"),
        ):
            if re.search(pattern, currency_text, re.I):
                currency = code
                break
        return ExtractedDocument(
            source_filename=filename,
            source_type=DocumentType.PDF,
            document_number=number,
            issuer_name=labeled_value(text, "issuer"),
            recipient_name=labeled_value(text, "recipient"),
            issue_date=parse_date(labeled_value(text, "date")),
            total_amount=total,
            currency=currency,
            line_items=items,
            raw_metadata={"page_count": page_count},
        )
