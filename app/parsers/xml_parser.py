"""Extração de faturas XML genéricas e NF-e com namespace."""

from decimal import Decimal
from pathlib import Path
from xml.etree.ElementTree import Element, ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import parse

from app.parsers.base import DocumentParser, ParserError
from app.parsers.values import money, parse_date, parse_decimal
from app.schemas.documents import DocumentType, ExtractedDocument, LineItem


def text_at(root: Element, path: str) -> str | None:
    return (root.findtext(path) or "").strip() or None


def extract_items(nodes: list[Element], fiscal: bool) -> list[LineItem]:
    description, quantity, price, total = (
        ("xProd", "qCom", "vUnCom", "vProd")
        if fiscal
        else ("Description", "Quantity", "UnitPrice", "Total")
    )
    items: list[LineItem] = []
    for node in nodes:
        count = parse_decimal(text_at(node, quantity))
        unit_price = parse_decimal(text_at(node, price))
        line_total = parse_decimal(text_at(node, total))
        count = Decimal(1) if count is None else count
        unit_price = Decimal(0) if unit_price is None else unit_price
        items.append(
            LineItem(
                description=text_at(node, description) or "Item sem descrição",
                quantity=count,
                unit_price=unit_price,
                total=money(count * unit_price) if line_total is None else line_total,
            )
        )
    return items


class XMLDocumentParser(DocumentParser):
    extension = ".xml"

    def parse(self, path: Path, filename: str) -> ExtractedDocument:
        try:
            root = parse(
                path, forbid_dtd=True, forbid_entities=True, forbid_external=True
            ).getroot()
        except DefusedXmlException as exc:
            raise ParserError("Declarações DTD e entidades XML são proibidas.") from exc
        except (OSError, ParseError, ValueError) as exc:
            raise ParserError("Não foi possível ler o XML.") from exc

        if root is None:
            raise ParserError("O XML está sem elemento raiz.")
        for element in root.iter():
            element.tag = element.tag.rsplit("}", 1)[-1]
        fiscal_root = root if root.tag == "infNFe" else root.find(".//infNFe")
        if fiscal_root is not None:
            return self._extract(fiscal_root, filename, fiscal=True)
        if root.tag.casefold() != "invoice":
            raise ParserError("Estrutura XML não reconhecida. Use uma fatura XML ou NF-e.")
        return self._extract(root, filename, fiscal=False)

    def _extract(self, root: Element, filename: str, *, fiscal: bool) -> ExtractedDocument:
        if fiscal:
            number, date = "ide/nNF", "ide/dhEmi"
            issuer, recipient = "emit/xNome", "dest/xNome"
            total_path, item_path = "total/ICMSTot/vNF", "det/prod"
        else:
            number, date = "Number", "IssueDate"
            issuer, recipient = "Issuer/Name", "Recipient/Name"
            total_path, item_path = "Total", "Items/Item"

        items = extract_items(root.findall(item_path), fiscal)
        total = parse_decimal(text_at(root, total_path))
        if total is None and items:
            total = sum((item.total for item in items), start=Decimal(0))
        currency = "BRL" if fiscal else text_at(root, "Currency")
        document_number = text_at(root, number)
        if document_number is None and total is None:
            raise ParserError("O XML não contém número, total ou itens reconhecíveis.")
        return ExtractedDocument(
            source_filename=filename,
            source_type=DocumentType.XML,
            document_number=document_number,
            issuer_name=text_at(root, issuer),
            recipient_name=text_at(root, recipient),
            issue_date=parse_date(
                text_at(root, date) or (text_at(root, "ide/dEmi") if fiscal else None)
            ),
            total_amount=total,
            currency=currency.upper() if currency else None,
            line_items=items,
            raw_metadata={"layout": "NF-e" if fiscal else "invoice"},
        )
