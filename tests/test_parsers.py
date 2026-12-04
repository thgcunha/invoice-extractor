from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from app.parsers.base import ParserError
from app.parsers.factory import build_default_registry
from app.parsers.pdf_parser import PDFDocumentParser
from app.parsers.xml_parser import XMLDocumentParser

FIXTURES = Path(__file__).parent / "fixtures"


def test_generic_xml_extracts_invoice() -> None:
    doc = XMLDocumentParser().parse(FIXTURES / "sample_invoice.xml", "sample_invoice.xml")
    assert doc.document_number == "INV-2026-0001"
    assert doc.currency == "BRL"
    assert doc.total_amount == Decimal("300.00")
    assert doc.line_items[0].quantity == Decimal(2)


def test_fiscal_xml_supports_namespace_and_timezone() -> None:
    doc = XMLDocumentParser().parse(FIXTURES / "sample_nfe.xml", "sample_nfe.xml")
    assert doc.document_number == "000123456"
    assert doc.issue_date == datetime(2026, 4, 15, 13, 30, tzinfo=UTC)
    assert doc.total_amount == Decimal("76.50")


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("<Invoice>", "ler o XML"),
        ("<!DOCTYPE Invoice><Invoice/>", "DTD"),
        ("<Other/>", "estrutura XML"),
    ],
)
def test_xml_errors_are_controlled(tmp_path: Path, content: str, message: str) -> None:
    path = tmp_path / "sample.xml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ParserError, match=f"(?i){message}"):
        XMLDocumentParser().parse(path, path.name)


def test_pdf_extracts_labeled_values_and_table() -> None:
    doc = PDFDocumentParser().parse(FIXTURES / "sample_invoice.pdf", "sample_invoice.pdf")
    assert doc.document_number == "FAT-2026-0042"
    assert doc.issuer_name == "Empresa Exemplo"
    assert doc.currency == "BRL"
    assert doc.total_amount == Decimal("300.00")
    assert doc.line_items[0].unit_price == Decimal("150.00")


def test_invalid_pdf_raises_parser_error(tmp_path: Path) -> None:
    path = tmp_path / "invalid.pdf"
    path.write_bytes(b"Not a PDF")
    with pytest.raises(ParserError, match="ler o PDF"):
        PDFDocumentParser().parse(path, path.name)


def test_registry_chooses_by_extension() -> None:
    registry = build_default_registry()
    assert isinstance(registry.resolve("fatura.XML"), XMLDocumentParser)
    assert isinstance(registry.resolve("fatura.pdf"), PDFDocumentParser)
    with pytest.raises(ParserError):
        registry.resolve("fatura.docx")
