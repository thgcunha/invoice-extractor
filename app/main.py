"""Aplicação FastAPI e ciclo de vida do banco."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.middleware.base import RequestResponseEndpoint

from app.api.dependencies import SessionDep
from app.api.documents import UPLOAD_PATH, router
from app.config import Settings
from app.db import build_engine, initialize_database
from app.parsers.factory import build_default_registry


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(api: FastAPI) -> AsyncIterator[None]:
        engine = build_engine(config.database_url)
        try:
            await initialize_database(engine)
            api.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
            yield
        finally:
            await engine.dispose()

    api = FastAPI(title="Invoice Extractor", version="1.0.0", lifespan=lifespan)
    api.state.settings = config
    api.state.registry = build_default_registry()
    api.include_router(router)

    @api.middleware("http")
    async def limit_upload_body(request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Limita o corpo antes de o framework abrir os arquivos multipart.
        if request.method == "POST" and request.url.path.rstrip("/") == UPLOAD_PATH:
            limit = config.max_upload_files * config.max_upload_bytes + 1024 * 1024
            length = request.headers.get("content-length", "")
            if (
                not length.isascii()
                or not length.isdecimal()
                or request.headers.get("transfer-encoding")
            ):
                return JSONResponse(
                    {"detail": "Informe o tamanho total em Content-Length."}, status_code=411
                )
            if len(length) > 10 or int(length) > limit:
                return JSONResponse(
                    {"detail": "O lote excede o tamanho permitido."}, status_code=413
                )
        return await call_next(request)

    @api.get("/health", tags=["health"])
    async def health(session: SessionDep) -> JSONResponse:
        try:
            await session.execute(text("SELECT 1"))
        except SQLAlchemyError:
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return JSONResponse({"status": "ok"})

    return api


app = create_app()
