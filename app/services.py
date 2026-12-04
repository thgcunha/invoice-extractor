"""Orquestra extração e persistência de cada resultado."""

import logging
from pathlib import Path

from anyio.to_thread import run_sync
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.documents import DocumentLineItemRecord, DocumentRecord
from app.parsers.base import ParserError, ParserRegistry
from app.schemas.documents import DocumentStatus, DocumentType

logger = logging.getLogger(__name__)


class DocumentProcessingService:
    def __init__(self, registry: ParserRegistry, session: AsyncSession) -> None:
        self._registry = registry
        self._session = session

    async def process_file(self, path: Path, filename: str) -> DocumentRecord:
        parser = self._registry.resolve(filename)
        source_type = DocumentType(parser.extension.removeprefix("."))
        try:
            extracted = await run_sync(parser.parse, path, filename)
        except ParserError as exc:
            record = self._failed(filename, source_type, str(exc))
        except ValidationError:
            record = self._failed(
                filename, source_type, "Os dados extraídos estão fora do formato aceito."
            )
        except Exception:
            logger.exception("Falha inesperada durante a extração de %s", source_type.value)
            record = self._failed(filename, source_type, "Erro inesperado durante a extração.")
        else:
            record = DocumentRecord(
                **extracted.model_dump(exclude={"line_items"}),
                status=DocumentStatus.PROCESSED,
                line_items=[
                    DocumentLineItemRecord(
                        description=item.description,
                        quantity=item.quantity,
                        unit_price=item.unit_price,
                        total=item.total,
                    )
                    for item in extracted.line_items
                ],
            )

        self._session.add(record)
        await self._session.flush()
        return record

    @staticmethod
    def _failed(filename: str, source_type: DocumentType, message: str) -> DocumentRecord:
        return DocumentRecord(
            source_filename=filename,
            source_type=source_type,
            status=DocumentStatus.FAILED,
            error_message=message,
        )
