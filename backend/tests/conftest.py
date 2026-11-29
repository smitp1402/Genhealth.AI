"""Test setup: a separate PostgreSQL database, emptied before every test.

Start the database first: `docker compose up -d db` (from the project root).
"""

import os
from collections.abc import Iterator

import psycopg
import pytest
from fastapi.testclient import TestClient

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://intake:intake@127.0.0.1:5433/intake_test"
)
# Set before the app is imported, so the settings never point at a real database or a real key.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["INTAKE_EXTRACTOR"] = "fake"

from app.db import Base, get_engine  # noqa: E402
from app.main import app  # noqa: E402


def _create_test_database() -> None:
    base_url, _, name = TEST_DATABASE_URL.rpartition("/")
    with psycopg.connect(f"{base_url}/postgres", autocommit=True) as connection:
        exists = connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (name,)
        ).fetchone()
        if not exists:
            connection.execute(f'CREATE DATABASE "{name}"')


@pytest.fixture(scope="session", autouse=True)
def database() -> Iterator[None]:
    _create_test_database()
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def clean_tables(database: None) -> Iterator[None]:
    with get_engine().begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
