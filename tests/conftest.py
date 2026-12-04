from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from app.db import build_engine, initialize_database


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    database = build_engine("sqlite+aiosqlite:///:memory:")
    try:
        await initialize_database(database)
        yield database
    finally:
        await database.dispose()
