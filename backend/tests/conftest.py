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
os.environ["JWT_SECRET"] = "test-only-signing-secret-not-used-anywhere-else"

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
def anon_client() -> Iterator[TestClient]:
    """A client that is not signed in."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def client(anon_client: TestClient) -> TestClient:
    """A client signed in as a fresh test user; every request carries that user's token."""
    response = anon_client.post(
        "/api/auth/register",
        json={"email": "tester@example.com", "password": "test-password-123"},
    )
    token = response.json()["data"]["access_token"]
    anon_client.headers["Authorization"] = f"Bearer {token}"
    return anon_client
