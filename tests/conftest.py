"""Shared test setup.

Database tests run against the separate test database, inside a schema that is created for the
test and dropped afterwards. They never touch the real `plan_analyzer` database or any table that
already exists.
"""

import os
import uuid
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
from dotenv import load_dotenv

ROOT = Path(__file__).parent.parent
load_dotenv(ROOT / ".env")


def test_database_url() -> str:
    """TEST_DATABASE_URL if set; otherwise DATABASE_URL with the database name + '_test'."""
    if os.environ.get("TEST_DATABASE_URL"):
        return os.environ["TEST_DATABASE_URL"]
    parts = urlsplit(os.environ["DATABASE_URL"])
    return urlunsplit(parts._replace(path=parts.path.rstrip("/") + "_test"))


@pytest.fixture
def db():
    """A connection whose tables live in a throwaway schema."""
    schema = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(test_database_url(), autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
        conn.execute(f"SET search_path TO {schema}")
        conn.execute((ROOT / "db" / "schema.sql").read_text())
        try:
            yield conn
        finally:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")
