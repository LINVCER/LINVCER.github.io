"""
backend/db.py — PostgreSQL 数据库访问层
"""
import os
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

import psycopg2
from psycopg2.extras import RealDictCursor

DB_CONFIG = {
    "host": os.getenv("POSTGRES_HOST", "192.168.153.100"),  # VM IP
    "port": int(os.getenv("POSTGRES_PORT", "5432")),
    "dbname": os.getenv("POSTGRES_DB", "order_analytics"),
    "user": os.getenv("POSTGRES_USER", "order_app"),
    "password": os.getenv("POSTGRES_PASSWORD", "order_pass_2024"),
}

SEARCH_PATH = os.getenv("POSTGRES_SCHEMA", "analytics")


def get_conn():
    conn = psycopg2.connect(**DB_CONFIG)
    conn.cursor().execute(f"SET search_path TO {SEARCH_PATH}")
    return conn


def _serialize(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _serialize_row(row: dict) -> dict:
    return {k: _serialize(v) for k, v in row.items()}


def query_all(sql: str, params=None) -> list[dict]:
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params or ())
            return [_serialize_row(dict(row)) for row in cur.fetchall()]


def query_one(sql: str, params=None) -> Optional[dict]:
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params or ())
            row = cur.fetchone()
            return _serialize_row(dict(row)) if row else None


def execute(sql: str, params=None, returning: bool = False):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params or ())
            result = _serialize_row(dict(cur.fetchone())) if returning else None
        conn.commit()
    return result
