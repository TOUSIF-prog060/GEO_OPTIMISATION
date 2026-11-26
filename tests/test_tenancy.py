"""Workspace scoping (production plan P1b): connections, scripts, project config, migration."""

from __future__ import annotations

import os
import re

import pytest

from src import db, tenancy
from src.config import ROOT_DIR, load_project_config

WS = "11111111-1111-1111-1111-111111111111"


class Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class FakeConn:
    def __init__(self, answers: dict[str, list] | None = None):
        self.answers, self.sql, self.commits, self.closed = answers or {}, [], 0, False

    def execute(self, sql, params=None):
        self.sql.append((" ".join(sql.split()), params))
        for needle, rows in self.answers.items():
            if needle in sql:
                return Rows(rows)
        return Rows([])

    def commit(self):
        self.commits += 1

    def close(self):
        self.closed = True


def test_use_workspace_sets_and_restores() -> None:
    assert tenancy.current_workspace() is None
    with tenancy.use_workspace(WS):
        assert tenancy.current_workspace() == WS
    assert tenancy.current_workspace() is None
    with pytest.raises(ValueError), tenancy.use_workspace("not-a-uuid"):
        pass


def test_enter_switches_role_sets_workspace_and_commits() -> None:
    conn = FakeConn()
    tenancy.enter(conn, WS)
    assert conn.sql == [
        ("SET ROLE app_tenant", None),
        ("SELECT set_config('app.workspace_id', %s, false)", (WS,)),
    ]
    assert conn.commits == 1  # a later rollback cannot undo the switch


def test_get_conn_is_scoped_only_inside_a_workspace(monkeypatch) -> None:
    opened: list[FakeConn] = []
    monkeypatch.setattr(
        db.psycopg, "connect", lambda *a, **k: opened.append(FakeConn()) or opened[-1]
    )
    db.get_conn("postgresql://x")
    assert opened[0].sql == []  # unscoped: accounts and migrations
    with tenancy.use_workspace(WS):
        db.get_conn("postgresql://x")
    assert ("SET ROLE app_tenant", None) in opened[1].sql


def test_get_conn_closes_the_connection_if_scoping_fails(monkeypatch) -> None:
    conn = FakeConn()
    monkeypatch.setattr(db.psycopg, "connect", lambda *a, **k: conn)
    monkeypatch.setattr(tenancy, "enter", lambda c, ws: (_ for _ in ()).throw(RuntimeError("x")))
    with tenancy.use_workspace(WS), pytest.raises(RuntimeError):
        db.get_conn("postgresql://x")
    assert conn.closed


def test_resolve_workspace_by_id_slug_or_oldest() -> None:
    conn = FakeConn({"WHERE workspace_id": [(WS,)], "WHERE slug": [(WS,)],
                     "ORDER BY created_at": [(WS,)]})  # fmt: skip
    assert tenancy.resolve_workspace(conn, WS) == WS
    assert tenancy.resolve_workspace(conn, "sephora-india-pilot") == WS
    assert tenancy.resolve_workspace(conn) == WS
    with pytest.raises(LookupError):
        tenancy.resolve_workspace(FakeConn(), "missing")
    with pytest.raises(LookupError, match="migrations"):
        tenancy.resolve_workspace(FakeConn())


def test_project_for_takes_brands_and_market_from_the_workspace() -> None:
    base = load_project_config()
    conn = FakeConn({
        "FROM workspaces": [("lakme-watch", "IN", "hi")],
        "FROM brands": [("Lakmé", True, ["Lakmé", "lakmeindia.com"]), ("Maybelline", False, [])],
    })  # fmt: skip
    p = tenancy.project_for(conn, base)
    assert (p.project, p.market, p.language) == ("lakme-watch", "IN", "hi")
    assert p.target.name == "Lakmé" and [b.name for b in p.competitors] == ["Maybelline"]
    assert p.competitors[0].aliases == ["Maybelline"]  # a brand without aliases matches its name
    assert p.providers == base.providers  # engines stay platform config


def test_project_for_needs_brands() -> None:
    conn = FakeConn({"FROM workspaces": [("new", "IN", "en")]})
    with pytest.raises(ValueError, match="no brands"):
        tenancy.project_for(conn, load_project_config())


# ---------------------------------------------------------------- the migration


MIGRATIONS = ROOT_DIR / "db" / "migrations"
# Tables that are not one workspace's data: platform bookkeeping, accounts (scoped by their
# own queries), the shared knowledge base, and LangGraph's checkpoints (reached only after an
# agent_runs ownership check).
NOT_TENANT = {"schema_migrations", "organizations", "workspaces", "memberships", "invitations",
              "audit_log", "kb_documents", "kb_chunks"}  # fmt: skip


def _tenant_tables() -> set[str]:
    sql = (MIGRATIONS / "009_workspace_tenancy.sql").read_text(encoding="utf-8")
    block = re.search(r"tenant_tables text\[\] := ARRAY\[(.*?)\];", sql, re.S)
    assert block
    return set(re.findall(r"'([a-z_]+)'", block.group(1)))


def test_every_table_is_either_workspace_scoped_or_deliberately_shared() -> None:
    """Fails when a new table is added without deciding whose data it is."""
    created = set()
    for f in sorted(MIGRATIONS.glob("*.sql")):
        created |= set(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", f.read_text("utf-8")))
    tenant = _tenant_tables()
    assert not tenant & NOT_TENANT
    assert created - NOT_TENANT == tenant, sorted(created - NOT_TENANT ^ tenant)


# ---------------------------------------------------------------- live database (opt-in)


@pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 (uses the DB)")
def test_isolation_in_the_real_database() -> None:
    """Two workspaces in one transaction, rolled back: neither sees or writes the other."""
    conn = db.get_conn()
    try:
        pilot = tenancy.resolve_workspace(conn)
        org = conn.execute("SELECT org_id FROM workspaces LIMIT 1").fetchone()[0]
        other = conn.execute(
            "INSERT INTO workspaces (org_id, name, slug) VALUES (%s, 'Test', 'zz-isolation-test') "
            "RETURNING workspace_id::text",
            (org,),
        ).fetchone()[0]
        conn.execute("SET ROLE app_tenant")
        conn.execute("SELECT set_config('app.workspace_id', %s, false)", (other,))
        assert conn.execute("SELECT count(*) FROM bronze_responses").fetchone()[0] == 0
        conn.execute("INSERT INTO brands (name, aliases, market) VALUES ('Z', '{Z}', 'IN')")
        conn.execute("SELECT set_config('app.workspace_id', %s, false)", (pilot,))
        assert conn.execute("SELECT count(*) FROM brands WHERE name = 'Z'").fetchone()[0] == 0
        with pytest.raises(Exception, match="row-level security|permission"):
            conn.execute(
                "INSERT INTO brands (workspace_id, name, aliases, market) "
                "VALUES (%s, 'Y', '{Y}', 'IN')",
                (other,),
            )
    finally:
        conn.rollback()
        conn.close()


@pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 (uses the DB)")
def test_dashboard_read_queries_run_in_a_workspace() -> None:
    """Every read the dashboard makes, run for real inside the oldest workspace. Unit tests
    mock the database, so SQL that Postgres rejects (e.g. after a key change) shows up here."""
    from src import reporting
    from src.api import queries
    from src.diagnostics.repository import load_source_share, load_visibility
    from src.experimentation.repository import list_experiments
    from src.opportunities.repository import list_opportunities

    with db.get_conn() as plain:
        ws = tenancy.resolve_workspace(plain)
    with tenancy.use_workspace(ws), db.get_conn() as conn:
        runs = queries.list_runs_full(conn)
        queries.list_custom_questions(conn)
        history = reporting.visibility_history(conn)
        reporting.pipeline_counts(conn)
        reporting.kpi_deltas(history)
        reporting.category_matrix(conn)
        reporting.top_opportunities(conn, 6)
        reporting.ops_stats(conn)
        list_opportunities(conn, None)
        list_experiments(conn)
        tenancy.project_for(conn, load_project_config())
        if runs:
            run_id = str(runs[0]["run_id"])
            queries.run_detail(conn, run_id)
            queries.list_responses(conn, run_id, 5)
            load_visibility(conn, run_id)
            load_source_share(conn, run_id)
