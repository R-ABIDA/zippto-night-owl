"""Centralized database connection layer (PostgreSQL via SQLAlchemy + psycopg2, with SQLite fallback).

Reads credentials strictly from environment variables or a local `.env` file (gitignored).
Never hardcodes passwords or commits secrets.
"""
from __future__ import annotations

import logging
import os
from functools import lru_cache
from typing import Any

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, URL

from src import config

load_dotenv(config.PROJECT_ROOT / ".env")
logger = logging.getLogger(__name__)


def build_postgres_url() -> str | URL | None:
    """Return a PostgreSQL SQLAlchemy URL from env vars if configured, else None."""
    direct = os.getenv("DATABASE_URL", "").strip()
    if direct:
        if direct.startswith("postgres://"):
            direct = "postgresql://" + direct[len("postgres://"):]
        return direct

    pg_user = os.getenv("PGUSER", "").strip()
    pg_password = os.getenv("PGPASSWORD", "")
    pg_db = os.getenv("PGDATABASE", "").strip()
    if pg_user and pg_db and pg_password:
        return URL.create(
            drivername="postgresql+psycopg2",
            username=pg_user,
            password=pg_password,
            host=os.getenv("PGHOST", "localhost").strip() or "localhost",
            port=int(os.getenv("PGPORT", "5432")),
            database=pg_db,
        )
    return None


@lru_cache(maxsize=1)
def get_engine_and_backend() -> tuple[Engine, str]:
    """Create and validate SQLAlchemy engine. Prefers PostgreSQL; falls back to SQLite."""
    pg_url = build_postgres_url()
    if pg_url is not None:
        try:
            engine = create_engine(pg_url, pool_pre_ping=True, future=True)
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("Connected to PostgreSQL analytical database.")
            return engine, "postgresql"
        except Exception as exc:
            logger.warning("PostgreSQL unavailable (%s). Falling back to local SQLite DB.", exc)

    sqlite_url = f"sqlite:///{config.SQLITE_DB_PATH.as_posix()}"
    engine = create_engine(sqlite_url, future=True)
    return engine, "sqlite"


def get_backend_name() -> str:
    """Return active backend name: 'postgresql' or 'sqlite'."""
    return get_engine_and_backend()[1]


def get_db_status() -> dict[str, Any]:
    """Return safe, credential-free status metadata for dashboard/CLI display."""
    engine, backend = get_engine_and_backend()
    if backend == "postgresql":
        url = engine.url
        return {
            "backend": "postgresql",
            "label": f"PostgreSQL ({url.host}:{url.port or 5432}/{url.database})",
            "connected": True,
            "configured": True,
        }
    return {
        "backend": "sqlite",
        "label": f"SQLite local fallback ({config.SQLITE_DB_PATH.name})",
        "connected": config.SQLITE_DB_PATH.exists(),
        "configured": build_postgres_url() is not None,
    }


def adapt_sql_for_backend(sql: str, backend: str) -> str:
    """Adapt boolean literals and numeric casts between canonical PostgreSQL and SQLite fallback."""
    out = sql
    if backend == "postgresql":
        pg_reps = [
            ("is_since_launch = 1", "is_since_launch = TRUE"),
            ("is_since_launch = 0", "is_since_launch = FALSE"),
            ("is_night_order = 1", "is_night_order = TRUE"),
            ("is_night_order = 0", "is_night_order = FALSE"),
            ("is_on_time = 1", "is_on_time = TRUE"),
            ("is_on_time = 0", "is_on_time = FALSE"),
            ("is_zero_order_night = 1", "is_zero_order_night = TRUE"),
            ("is_zero_order_night = 0", "is_zero_order_night = FALSE"),
        ]
        for old, new in pg_reps:
            out = out.replace(old, new)
        return out

    # SQLite fallback: adapt canonical PostgreSQL syntax to SQLite
    sq_reps = [
        ("::NUMERIC", ""),
        ("::SMALLINT", ""),
        ("= TRUE", "= 1"),
        ("= FALSE", "= 0"),
    ]
    for old, new in sq_reps:
        out = out.replace(old, new)
    return out


# Backward-compatible alias
adapt_bool_literals = adapt_sql_for_backend


def run_query(query: str, backend_override: str | None = None) -> pd.DataFrame:
    """Execute a SELECT query against the active database backend (PostgreSQL or SQLite)."""
    if backend_override == "sqlite":
        engine = create_engine(f"sqlite:///{config.SQLITE_DB_PATH.as_posix()}", future=True)
        backend = "sqlite"
    else:
        engine, backend = get_engine_and_backend()

    sql = adapt_sql_for_backend(query, backend)
    with engine.connect() as conn:
        return pd.read_sql_query(text(sql), conn)


def reset_engine_cache() -> None:
    """Clear cached SQLAlchemy engine (useful after updating .env or in tests)."""
    get_engine_and_backend.cache_clear()

