import asyncio
import os

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import create_async_engine

TEST_DB_NAME = "ecommerce_test"
ADMIN_URL = "postgresql://postgres:postgres@localhost:5432/postgres"
TEST_URL = f"postgresql+asyncpg://postgres:postgres@localhost:5432/{TEST_DB_NAME}"

# 必须在导入 app 之前设置，确保 app.db 使用测试库
os.environ["DATABASE_URL"] = TEST_URL

from app.db.base import Base
from app.db import models  # noqa: F401 注册所有表
from app.db import engine
from app.seed import seed


async def _recreate_database() -> None:
    conn = await asyncpg.connect(ADMIN_URL)
    try:
        await conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB_NAME} WITH (FORCE)")
        await conn.execute(f"CREATE DATABASE {TEST_DB_NAME}")
    finally:
        await conn.close()


async def _drop_database() -> None:
    conn = await asyncpg.connect(ADMIN_URL)
    try:
        await conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB_NAME} WITH (FORCE)")
    finally:
        await conn.close()


@pytest.fixture(scope="session", autouse=True)
def test_database():
    asyncio.run(_recreate_database())

    async def setup():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await seed()
        await engine.dispose()

    asyncio.run(setup())
    yield
    asyncio.run(engine.dispose())
    asyncio.run(_drop_database())