"""Upload e consultas de documentos."""

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

from anyio.to_thread import run_sync
from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi import Path as PathParam
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.dependencies import RegistryDep, SessionDep, SettingsDep
from app.models.documents import DocumentRecord
from app.parsers.base import ParserError
from app.schemas.documents import (
    DocumentDetailOut,
    DocumentRecordOut,
    DocumentStats,
    DocumentStatus,
    UploadResult,
)
from app.services import DocumentProcessingService

router = APIRouter(prefix="/api/documents", tags=["documents"])
UPLOAD_PATH = "/api/documents/upload"
_CHUNK_SIZE = 256 * 1024


def safe_filename(filename: str | None) -> str:
    name = (filename or "").replace(chr(92), "/").rsplit("/", 1)[-1].strip()
    if not name or len(name) > 255 or any(ord(char) < 32 for char in name):
        raise HTTPException(422, "Nome de arquivo inválido.")
    return name


async def stage_upload(upload: UploadFile, path: Path, limit: int) -> None:
    size = 0
    with path.open("wb") as destination:
        while chunk := await upload.read(_CHUNK_SIZE):
            size += len(chunk)
            if size > limit:
                raise HTTPException(413, "Um arquivo excede o tamanho permitido.")
            await run_sync(destination.write, chunk)
    if size == 0:
        raise HTTPException(422, "Arquivos vazios não são aceitos.")


@router.post(
    "/upload",
    response_model=list[UploadResult],
    responses={
        411: {"description": "Tamanho da requisição obrigatório"},
        413: {"description": "Limite excedido"},
        415: {"description": "Formato não suportado"},
    },
)
async def upload_documents(
    files: Annotated[list[UploadFile], File(description="Arquivos XML ou PDF")],
    session: SessionDep,
    settings: SettingsDep,
    registry: RegistryDep,
) -> list[UploadResult]:
    if not files or len(files) > settings.max_upload_files:
        raise HTTPException(422, f"Envie de 1 a {settings.max_upload_files} arquivos.")
    filenames = [safe_filename(upload.filename) for upload in files]
    try:
        for filename in filenames:
            registry.resolve(filename)
    except ParserError as exc:
        raise HTTPException(415, str(exc)) from exc

    service = DocumentProcessingService(registry, session)
    results: list[UploadResult] = []
    with TemporaryDirectory(prefix="invoice-") as folder:
        paths: list[Path] = []
        for index, upload in enumerate(files):
            path = Path(folder) / str(index)
            await stage_upload(upload, path, settings.max_upload_bytes)
            paths.append(path)
        async with session.begin():
            for path, filename in zip(paths, filenames, strict=True):
                record = await service.process_file(path, filename)
                results.append(
                    UploadResult(
                        filename=filename,
                        status=record.status,
                        document_id=record.id,
                        error_message=record.error_message,
                    )
                )
    return results


@router.get("")
async def list_documents(
    session: SessionDep,
    status: DocumentStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> list[DocumentRecordOut]:
    query = select(DocumentRecord).order_by(
        DocumentRecord.created_at.desc(), DocumentRecord.id.desc()
    )
    if status is not None:
        query = query.where(DocumentRecord.status == status)
    records = await session.scalars(query.offset(offset).limit(limit))
    return [DocumentRecordOut.model_validate(record) for record in records]


@router.get("/stats")
async def get_stats(session: SessionDep) -> DocumentStats:
    by_status = dict(
        (
            await session.execute(
                select(DocumentRecord.status, func.count()).group_by(DocumentRecord.status)
            )
        )
        .tuples()
        .all()
    )
    by_type = dict(
        (
            await session.execute(
                select(DocumentRecord.source_type, func.count()).group_by(
                    DocumentRecord.source_type
                )
            )
        )
        .tuples()
        .all()
    )
    totals = await session.execute(
        select(DocumentRecord.currency, func.sum(DocumentRecord.total_amount))
        .where(
            DocumentRecord.status == DocumentStatus.PROCESSED,
            DocumentRecord.currency.is_not(None),
            DocumentRecord.total_amount.is_not(None),
        )
        .group_by(DocumentRecord.currency)
    )
    return DocumentStats(
        total_documents=sum(by_status.values()),
        by_status=by_status,
        by_type=by_type,
        total_amount_by_currency={
            currency: amount
            for currency, amount in totals.tuples()
            if currency is not None and amount is not None
        },
    )


@router.get("/{document_id}")
async def get_document(
    document_id: Annotated[int, PathParam(gt=0)], session: SessionDep
) -> DocumentDetailOut:
    record = await session.scalar(
        select(DocumentRecord)
        .where(DocumentRecord.id == document_id)
        .options(selectinload(DocumentRecord.line_items))
    )
    if record is None:
        raise HTTPException(404, "Documento não encontrado.")
    return DocumentDetailOut.model_validate(record)
