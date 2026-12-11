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

_DANFE_MARKER = re.compile(r"^[ \t]*DANFE\b", re.I | re.M)
_DANFE_NUMBER = re.compile(
    r"^[ \t]*n[úu]mero da NF-e[ \t]*:[ \t]*(\d+)"
    r"(?=[ \t]*$|[ \t]+(?:s[ée]rie|data de emiss[ãa]o)[ \t]*:)",
    re.I | re.M,
)
_DANFE_DATE = re.compile(r"\bdata de emiss[ãa]o[ \t]*:[ \t]*(\d{2}/\d{2}/\d{4})\b", re.I)
_DANFE_TOTAL = re.compile(
    r"^[ \t]*valor total da nota(?: fiscal)?[ \t]*:[ \t]*(\S[^\r\n]*)$", re.I | re.M
)
_DANFE_ITEMS_HEADER = re.compile(
    r"c[óo]digo[ \t]+descri[çc][ãa]o[ \t]+(?:qtd\.?|quantidade)"
    r"[ \t]+v\.[ \t]*unit[áa]rio[ \t]+v\.[ \t]*total",
    re.I,
)
_DANFE_AMOUNT = r"(?:\d{1,3}(?:\.\d{3})+|\d+),\d+"
_DANFE_ITEM = re.compile(
    rf"\S+[ \t]+(?P<description>.+?)[ \t]+(?P<quantity>\d+(?:,\d+)?)[ \t]+"
    rf"(?P<unit_price>{_DANFE_AMOUNT})[ \t]+(?P<total>{_DANFE_AMOUNT})"
)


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


def extract_danfe_items(text: str) -> list[LineItem]:
    """Lê a tabela de produtos em colunas de texto do leiaute simplificado."""
    items: list[LineItem] = []
    in_table = False
    for line in text.splitlines():
        row = line.strip()
        if _DANFE_ITEMS_HEADER.fullmatch(row):
            in_table = True
            continue
        if not in_table:
            continue
        match = _DANFE_ITEM.fullmatch(row)
        if match is None:
            in_table = False
            continue
        items.append(
            LineItem(
                description=match["description"],
                quantity=Decimal(match["quantity"].replace(",", ".")),
                unit_price=Decimal(match["unit_price"].replace(".", "").replace(",", ".")),
                total=Decimal(match["total"].replace(".", "").replace(",", ".")),
            )
        )
    return items


def danfe_party(text: str, heading: str) -> str | None:
    match = re.search(
        rf"^[ \t]*{heading}[ \t]*\r?\n[ \t]*(\S[^\r\n]*)\r?\n[ \t]*(?:CNPJ|CPF)[ \t]*:",
        text,
        re.I | re.M,
    )
    return match[1].strip() if match else None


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
        danfe = _DANFE_MARKER.search(text) is not None
        number_match = _DANFE_NUMBER.search(text) if danfe else None
        date_match = _DANFE_DATE.search(text) if danfe else None
        total_match = _DANFE_TOTAL.search(text) if danfe else None
        raw_total = total_match[1].strip() if total_match else labeled_value(text, "total")
        if danfe and not items:
            items = extract_danfe_items(text)
        total = parse_decimal(raw_total)
        if total is None and items:
            total = sum((item.total for item in items), start=Decimal(0))
        number = number_match[1] if number_match else labeled_value(text, "number")
        if number is None and total is None:
            raise ParserError("O PDF não contém número, total ou itens reconhecíveis.")
        currency_text = raw_total or text
        currency = "BRL" if danfe else None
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
            issuer_name=labeled_value(text, "issuer")
            or (danfe_party(text, "emitente") if danfe else None),
            recipient_name=labeled_value(text, "recipient")
            or (danfe_party(text, r"destinatário(?:[ \t]*/[ \t]*remetente)?") if danfe else None),
            issue_date=parse_date(date_match[1] if date_match else labeled_value(text, "date")),
            total_amount=total,
            currency=currency,
            line_items=items,
            raw_metadata={"page_count": page_count, **({"layout": "danfe"} if danfe else {})},
        )
