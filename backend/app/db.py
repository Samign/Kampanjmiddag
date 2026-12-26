from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from .config import settings

SCHEMA = Path(__file__).with_name("schema.sql")


def connect(**kwargs) -> psycopg.Connection:
    return psycopg.connect(settings().database_url, row_factory=dict_row, **kwargs)


def migrate(conn: psycopg.Connection) -> None:
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('kampanjmiddag-schema'))")
        conn.execute(SCHEMA.read_text(encoding="utf-8"))
