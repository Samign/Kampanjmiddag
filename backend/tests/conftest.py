import os

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture
def conn():
    """An empty database with the schema and the basic foods. Needs TEST_DATABASE_URL (CI sets it)."""
    if not TEST_DB:
        pytest.skip("TEST_DATABASE_URL is not set")
    from app.config import settings
    from app.db import connect, migrate
    from app.nutrition.matcher import install_basics

    os.environ["DATABASE_URL"] = TEST_DB
    settings.cache_clear()
    with connect(autocommit=True) as c:
        c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
        migrate(c)
        install_basics(c)
        yield c
