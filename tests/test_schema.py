from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.documents import DocumentType, ExtractedDocument, LineItem


def test_line_item_normalizes_description_and_uses_decimal() -> None:
    item = LineItem(description="  Consultoria  ", unit_price=Decimal("10.50"))
    assert item.description == "Consultoria"
    assert item.quantity == Decimal("1")
    assert item.model_dump(mode="json")["unit_price"] == "10.50"


@pytest.mark.parametrize("description", ["", "   ", "x" * 501])
def test_line_item_rejects_invalid_description(description: str) -> None:
    with pytest.raises(ValidationError):
        LineItem(description=description)


def test_line_item_rejects_negative_quantity() -> None:
    with pytest.raises(ValidationError):
        LineItem(description="Consultoria", quantity=Decimal("-1"))


def test_documents_do_not_share_mutable_defaults() -> None:
    first = ExtractedDocument(source_filename="a.xml", source_type=DocumentType.XML)
    second = ExtractedDocument(source_filename="b.xml", source_type=DocumentType.XML)
    first.line_items.append(LineItem(description="Consultoria"))
    assert not second.line_items
    assert second.total_amount is None


def test_document_rejects_invalid_currency() -> None:
    with pytest.raises(ValidationError):
        ExtractedDocument(source_filename="a.xml", source_type=DocumentType.XML, currency="REAL")
