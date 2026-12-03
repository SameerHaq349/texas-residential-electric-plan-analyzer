"""Shared test setup: makes the database tests run by default instead of being skipped.

The DB tests wipe their tables, so they must never point at the real database. If TEST_DATABASE_URL
isn't set, they use the same Postgres server as DATABASE_URL (from .env) with the database name
plan_analyzer_test. Create it once:

    createdb -U postgres plan_analyzer_test
    psql -U postgres plan_analyzer_test -f schema.sql
"""

import os

from dotenv import load_dotenv
from psycopg.conninfo import conninfo_to_dict, make_conninfo

TEST_DB_NAME = "plan_analyzer_test"

load_dotenv()

_real = os.environ.get("DATABASE_URL")
if _real and not os.environ.get("TEST_DATABASE_URL"):
    os.environ["TEST_DATABASE_URL"] = make_conninfo(_real, dbname=TEST_DB_NAME)

_test = os.environ.get("TEST_DATABASE_URL")
if _real and _test:
    def _target(url: str) -> tuple:
        info = conninfo_to_dict(url)
        return info.get("host"), info.get("port"), info.get("dbname")

    if _target(_real) == _target(_test):
        raise RuntimeError("TEST_DATABASE_URL points at the real database; the tests would wipe it")
