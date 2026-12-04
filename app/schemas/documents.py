"""Contratos de extração e respostas da API."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints

Money = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
Quantity = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=3)]
UnitPrice = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=6)]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
Filename = Annotated[str, StringConstraints(min_length=1, max_length=255)]


class DocumentType(StrEnum):
    """Formato de origem do documento."""

    XML = "xml"
    PDF = "pdf"


class DocumentStatus(StrEnum):
    """Resultado do processamento síncrono."""

    PROCESSED = "processed"
    FAILED = "failed"


class LineItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    description: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ]
    quantity: Quantity = Decimal("1")
    unit_price: UnitPrice = Decimal("0")
    total: Money = Decimal("0")


class ExtractedDocument(BaseModel):
    """Contrato produzido por todos os extratores."""

    source_filename: Filename
    source_type: DocumentType
    document_number: str | None = Field(default=None, max_length=100)
    issuer_name: str | None = Field(default=None, max_length=255)
    recipient_name: str | None = Field(default=None, max_length=255)
    issue_date: datetime | None = None
    total_amount: Money | None = None
    currency: Currency | None = None
    line_items: list[LineItem] = Field(default_factory=list)
    raw_metadata: dict[str, JsonValue] = Field(default_factory=dict)


class DocumentRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_filename: Filename
    source_type: DocumentType
    status: DocumentStatus
    document_number: str | None
    issuer_name: str | None
    recipient_name: str | None
    issue_date: datetime | None
    total_amount: Decimal | None
    currency: str | None
    created_at: datetime
    error_message: str | None = None


class DocumentDetailOut(DocumentRecordOut):
    line_items: list[LineItem] = Field(default_factory=list)
    raw_metadata: dict[str, JsonValue] = Field(default_factory=dict)


class UploadResult(BaseModel):
    filename: str
    status: DocumentStatus
    document_id: int
    error_message: str | None = None


class DocumentStats(BaseModel):
    total_documents: int
    total_amount_by_currency: dict[str, Decimal]
    by_status: dict[DocumentStatus, int]
    by_type: dict[DocumentType, int]
