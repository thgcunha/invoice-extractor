"""Modelos de persistência com valores monetários decimais."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import JsonValue
from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Index, Numeric, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.schemas.documents import DocumentStatus, DocumentType


class Base(DeclarativeBase):
    pass


class DocumentRecord(Base):
    __tablename__ = "documents"
    __table_args__ = (Index("ix_documents_status_created", "status", "created_at", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source_filename: Mapped[str] = mapped_column(String(255))
    source_type: Mapped[DocumentType] = mapped_column(Enum(DocumentType, name="document_type"))
    status: Mapped[DocumentStatus] = mapped_column(Enum(DocumentStatus, name="document_status"))
    document_number: Mapped[str | None] = mapped_column(String(100))
    issuer_name: Mapped[str | None] = mapped_column(String(255))
    recipient_name: Mapped[str | None] = mapped_column(String(255))
    issue_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    error_message: Mapped[str | None] = mapped_column(Text)
    raw_metadata: Mapped[dict[str, JsonValue]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    line_items: Mapped[list[DocumentLineItemRecord]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="DocumentLineItemRecord.id",
    )


class DocumentLineItemRecord(Base):
    __tablename__ = "document_line_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    description: Mapped[str] = mapped_column(String(500))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    document: Mapped[DocumentRecord] = relationship(back_populates="line_items")
