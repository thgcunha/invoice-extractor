"""Criação do banco e sessões assíncronas isoladas por requisição."""

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.models.documents import Base


def build_engine(database_url: str) -> AsyncEngine:
    return create_async_engine(database_url, pool_pre_ping=True, hide_parameters=True)


async def initialize_database(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
