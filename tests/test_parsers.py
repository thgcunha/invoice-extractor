from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from reportlab.pdfgen.canvas import Canvas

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


def test_danfe_extracts_invoice_total_and_unruled_items(tmp_path: Path) -> None:
    output = tmp_path / "sample_danfe.pdf"
    pdf = Canvas(str(output))
    text = pdf.beginText(54, 770)
    for line in (
        "DANFE SIMPLIFICADO",
        "Número da NF-e: 000123 Série: 001 Data de emissão: 10/05/2026",
        "EMITENTE",
        "Empresa Exemplo",
        "CNPJ: TESTE",
        "DESTINATÁRIO / REMETENTE",
        "Cliente Exemplo",
        "CNPJ: TESTE",
        "DADOS DOS PRODUTOS / SERVIÇOS",
        "Código Descrição Qtd V. unitário V. total",
        "P01 Serviço mensal 2 550,00 1.100,00",
        "P02 Item adicional 1 50,00 50,00",
        "RESUMO DO VALOR DA NOTA",
        "Valor total dos produtos: 1.150,00",
        "Valor do frete: 50,00",
        "VALOR TOTAL DA NOTA: 1.200,00",
    ):
        text.textLine(line)
    pdf.drawText(text)
    pdf.save()

    document = PDFDocumentParser().parse(output, output.name)

    assert document.document_number == "000123"
    assert document.issue_date == datetime(2026, 5, 10, tzinfo=UTC)
    assert document.issuer_name == "Empresa Exemplo"
    assert document.recipient_name == "Cliente Exemplo"
    assert document.currency == "BRL"
    assert document.total_amount == Decimal("1200.00")
    assert [item.description for item in document.line_items] == [
        "Serviço mensal",
        "Item adicional",
    ]
    assert [item.total for item in document.line_items] == [Decimal("1100.00"), Decimal("50.00")]


def test_registry_chooses_by_extension() -> None:
    registry = build_default_registry()
    assert isinstance(registry.resolve("fatura.XML"), XMLDocumentParser)
    assert isinstance(registry.resolve("fatura.pdf"), PDFDocumentParser)
    with pytest.raises(ParserError):
        registry.resolve("fatura.docx")
