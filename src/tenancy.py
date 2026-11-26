"""Workspace scoping for database work (production plan P1b).

Postgres enforces the separation (db/migrations/009_workspace_tenancy.sql): a connection that
has entered a workspace runs as the restricted role `app_tenant` with `app.workspace_id` set,
so row-level security limits every read and write to that workspace.

- API requests enter their workspace once the access check has passed (src/api/auth.py).
- Background jobs and scripts set the current workspace with `use_workspace`; every
  connection opened by `src.db.get_conn` inside it enters that workspace automatically.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID

import psycopg

from src.config import Brand, ProjectConfig

logger = logging.getLogger(__name__)

TENANT_ROLE = "app_tenant"

_current: ContextVar[str | None] = ContextVar("workspace_id", default=None)


def current_workspace() -> str | None:
    """The workspace set for this thread of work, or None."""
    return _current.get()


def _valid(workspace_id: str) -> str:
    try:
        return str(UUID(str(workspace_id)))
    except ValueError as exc:
        raise ValueError(f"Not a workspace id: {workspace_id!r}") from exc


@contextmanager
def use_workspace(workspace_id: str) -> Iterator[str]:
    """Run the enclosed work in one workspace (connections opened inside are scoped)."""
    token = _current.set(_valid(workspace_id))
    try:
        yield workspace_id
    finally:
        _current.reset(token)


def enter(conn: psycopg.Connection, workspace_id: str) -> None:
    """Scope an open connection to one workspace for the rest of its life.

    Committed at once: a later rollback in the caller must not undo the switch."""
    ws = _valid(workspace_id)
    conn.execute(f"SET ROLE {TENANT_ROLE}")
    conn.execute("SELECT set_config('app.workspace_id', %s, false)", (ws,))
    conn.commit()


def resolve_workspace(conn: psycopg.Connection, ref: str | None = None) -> str:
    """A workspace id from an id or slug; with no ref, the only (or oldest) workspace.
    For local use and scripts, where there is no signed-in person to choose one."""
    if ref:
        try:
            row = conn.execute(
                "SELECT workspace_id::text FROM workspaces WHERE workspace_id = %s",
                (_valid(ref),),
            ).fetchone()
        except ValueError:
            row = conn.execute(
                "SELECT workspace_id::text FROM workspaces WHERE slug = %s", (ref,)
            ).fetchone()
        if not row:
            raise LookupError(f"No workspace {ref!r}")
        return row[0]
    row = conn.execute(
        "SELECT workspace_id::text FROM workspaces ORDER BY created_at LIMIT 1"
    ).fetchone()
    if not row:
        raise LookupError("No workspace exists yet. Run the migrations (python -m src.db).")
    return row[0]


@contextmanager
def cli_workspace(ref: str | None = None) -> Iterator[str]:
    """Scripts: run in the workspace named by `ref` or the WORKSPACE env var (id or slug),
    else the oldest one. Logs which workspace was chosen."""
    from src.db import get_conn  # local import: src.db imports this module

    with get_conn() as conn:
        ws = resolve_workspace(conn, ref or os.getenv("WORKSPACE") or None)
    logger.info("Workspace %s", ws)
    with use_workspace(ws):
        yield ws


def load_brands(conn: psycopg.Connection) -> list[Brand]:
    """Brands of the workspace this connection has entered."""
    rows = conn.execute(
        "SELECT name, is_target, aliases FROM brands ORDER BY is_target DESC, name"
    ).fetchall()
    return [Brand(name=r[0], is_target=r[1], aliases=list(r[2]) or [r[0]]) for r in rows]


def project_for(conn: psycopg.Connection, base: ProjectConfig) -> ProjectConfig:
    """The project config of the connection's workspace: its brands, market and language
    from the database; engines and the analysis model from the platform config."""
    row = conn.execute("SELECT slug, market, language FROM workspaces").fetchone()
    if not row:
        raise LookupError("This connection has not entered a workspace.")
    brands = load_brands(conn)
    if not brands:
        raise ValueError("This workspace has no brands yet. Add them under Settings.")
    return base.model_copy(
        update={"project": row[0], "market": row[1], "language": row[2], "brands": brands}
    )
