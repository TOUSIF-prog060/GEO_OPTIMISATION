"""Shared FastAPI dependencies: database connection and settings."""

from __future__ import annotations

import logging
from collections.abc import Iterator

import psycopg
from fastapi import HTTPException
from psycopg.types.numeric import FloatLoader

from src.config import Settings, get_settings
from src.db import get_conn

logger = logging.getLogger(__name__)


def db() -> Iterator[psycopg.Connection]:
    try:
        conn = get_conn()
    except Exception as exc:
        logger.exception("DB connection failed")
        raise HTTPException(503, "Database unavailable") from exc
    # JSON for the browser: numeric -> float (Decimal would serialise as a string)
    conn.adapters.register_loader("numeric", FloatLoader)
    with conn:
        yield conn


def settings_dep() -> Settings:
    return get_settings()
