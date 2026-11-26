"""Sign-in and access control: token checks, workspace roles, and that no route is left open."""

from __future__ import annotations

import httpx
import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from src.accounts import Access, Principal, WorkspaceSummary
from src.api import auth, main
from src.api.jobs import JobManager
from src.config import Settings, load_project_config

WS = "11111111-1111-1111-1111-111111111111"
OTHER_WS = "22222222-2222-2222-2222-222222222222"
ALICE = Principal(user_id="aaaaaaaa-0000-0000-0000-000000000001", email="alice@x.com",
                  email_verified=True)  # fmt: skip


def settings(**kw) -> Settings:
    base = dict(project=load_project_config(), supabase_url="https://sb.test",
                supabase_publishable_key="pk", gemini_api_key="g",
                auth_required=True)  # fmt: skip
    return Settings(**{**base, **kw})


@pytest.fixture(autouse=True)
def _clear_cache():
    auth.token_cache.clear()
    yield
    auth.token_cache.clear()


# ---------------------------------------------------------------- token checks


def supabase(status: int, body: dict | None = None, seen: list | None = None) -> httpx.Client:
    def handler(req: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(req)
        return httpx.Response(status, json=body or {})

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_valid_token_becomes_principal_and_is_cached() -> None:
    seen: list[httpx.Request] = []
    body = {"id": ALICE.user_id, "email": "Alice@X.com", "email_confirmed_at": "2026-01-01"}
    client = supabase(200, body, seen)
    who = auth.verify_token("tok", settings(), client)
    assert who == ALICE  # email lower-cased, verified flag read
    assert seen[0].url == "https://sb.test/auth/v1/user"
    assert seen[0].headers["authorization"] == "Bearer tok" and seen[0].headers["apikey"] == "pk"
    assert auth.verify_token("tok", settings(), client) == ALICE
    assert len(seen) == 1  # second call served from cache


def test_unconfirmed_email_is_not_verified() -> None:
    who = auth.verify_token("t", settings(), supabase(200, {"id": "u", "email": "b@x.com"}))
    assert who.email_verified is False


@pytest.mark.parametrize("status,expected", [(401, 401), (403, 401), (500, 503)])
def test_rejected_or_failing_auth_server(status: int, expected: int) -> None:
    with pytest.raises(HTTPException) as e:
        auth.verify_token("bad", settings(), supabase(status))
    assert e.value.status_code == expected
    assert auth.token_cache.get("bad") is None


def test_auth_not_configured_is_503_not_open() -> None:
    with pytest.raises(HTTPException) as e:
        auth.verify_token("t", settings(supabase_url=None), supabase(200))
    assert e.value.status_code == 503


def test_unreachable_auth_server_is_503() -> None:
    def boom(req):
        raise httpx.ConnectError("down")

    with pytest.raises(HTTPException) as e:
        auth.verify_token("t", settings(), httpx.Client(transport=httpx.MockTransport(boom)))
    assert e.value.status_code == 503


@pytest.mark.parametrize("header", [None, "", "Basic abc", "Bearer ", "bearer"])
def test_missing_or_malformed_header_is_401(header) -> None:
    with pytest.raises(HTTPException) as e:
        auth._bearer(header)
    assert e.value.status_code == 401


# ---------------------------------------------------------------- endpoints and roles


class Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class FakeConn:
    """Records statements; answers workspace lookups with WS."""

    def __init__(self):
        self.sql: list[tuple] = []

    def execute(self, sql, params=None):
        self.sql.append((" ".join(sql.split()), params))
        return Rows([(WS,)] if "FROM workspaces" in sql else [])

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass


@pytest.fixture
def api(monkeypatch):
    """A client signed in as Alice; tests set her role per workspace."""
    roles: dict[str, str] = {}
    conn = FakeConn()
    main.app.dependency_overrides[main.settings_dep] = lambda: settings()
    main.app.dependency_overrides[main.db] = lambda: conn
    main.app.dependency_overrides[auth.current_principal] = lambda: ALICE
    main.jobs = JobManager()
    monkeypatch.setattr(auth.accounts, "get_role", lambda c, ws, uid: roles.get(ws))
    monkeypatch.setattr(
        auth.accounts, "list_workspaces_for",
        lambda c, uid: [WorkspaceSummary(workspace_id=w, name="W", slug="w", org_name="O",
                                         role=r) for w, r in roles.items()],  # fmt: skip
    )  # fmt: skip
    audit: list[tuple] = []
    monkeypatch.setattr(main.accounts, "record", lambda *a, **k: audit.append(a))
    yield TestClient(main.app), roles, audit
    main.app.dependency_overrides.clear()


def test_access_check_scopes_the_connection_to_the_workspace(api, monkeypatch) -> None:
    client, roles, _ = api
    roles[WS] = "viewer"
    seen: list = []
    monkeypatch.setattr(main.queries, "list_runs_full", lambda c: seen.append(c.sql[:]) or [])
    assert client.get("/api/runs").status_code == 200
    sql = seen[0]  # what had run on the request's connection before the route read data
    assert ("SET ROLE app_tenant", None) in sql
    assert ("SELECT set_config('app.workspace_id', %s, false)", (WS,)) in sql


def test_no_token_is_401() -> None:
    main.app.dependency_overrides[main.settings_dep] = lambda: settings()
    try:
        r = TestClient(main.app).get("/api/overview")
        assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
    finally:
        main.app.dependency_overrides.clear()


def test_health_stays_public() -> None:
    assert TestClient(main.app).get("/api/health").status_code == 200


def test_member_of_no_workspace_is_403(api) -> None:
    client, roles, _ = api
    assert client.get("/api/runs").status_code == 403


def test_other_workspace_is_403_same_message_for_bad_id(api) -> None:
    client, roles, _ = api
    roles[WS] = "owner"
    a = client.get("/api/runs", headers={"X-Workspace-Id": OTHER_WS})
    b = client.get("/api/runs", headers={"X-Workspace-Id": "not-a-uuid"})
    assert a.status_code == b.status_code == 403 and a.json() == b.json()


def test_two_workspaces_need_a_choice(api) -> None:
    client, roles, _ = api
    roles[WS], roles[OTHER_WS] = "viewer", "viewer"
    assert client.get("/api/runs").status_code == 400


def test_viewer_can_read_but_not_spend_or_approve(api, monkeypatch) -> None:
    client, roles, _ = api
    roles[WS] = "viewer"
    monkeypatch.setattr(main.queries, "list_runs_full", lambda c: [])
    assert client.get("/api/runs").status_code == 200
    r = client.post("/api/jobs/discovery", json={"providers": ["gemini"], "limit": 1})
    assert r.status_code == 403 and "editor" in r.json()["detail"]
    rv = client.post("/api/recommendations/r1/review", json={"status": "approved"})
    assert rv.status_code == 403
    assert client.post("/api/workspace/invitations", json={"email": "b@x.com"}).status_code == 403


def test_editor_review_records_signed_in_user_not_body(api, monkeypatch) -> None:
    client, roles, audit = api
    roles[WS] = "editor"
    calls: list = []
    monkeypatch.setattr(main, "review_recommendation", lambda *a: calls.append(a))
    body = {"status": "approved", "reviewer": "XX"}  # old clients still send initials
    r = client.post("/api/recommendations/r1/review", json=body)
    assert r.status_code == 200 and r.json()["reviewer"] == "alice@x.com"
    assert calls[0][1:] == ("r1", "approved", "alice@x.com", "")
    assert audit[0][1:4] == (WS, ALICE, "recommendation.approved")


def test_editor_cannot_manage_members_owner_can(api, monkeypatch) -> None:
    client, roles, _ = api
    roles[WS] = "editor"
    assert client.post("/api/workspace/invitations", json={"email": "b@x.com"}).status_code == 403
    roles[WS] = "owner"
    seen: list = []
    monkeypatch.setattr(main.accounts, "invite", lambda c, ws, by, e, r: seen.append((ws, e, r)))
    r = client.post("/api/workspace/invitations", json={"email": " B@X.com ", "role": "editor"})
    assert r.status_code == 200 and seen == [(WS, "b@x.com", "editor")]
    bad = client.post("/api/workspace/invitations", json={"email": "nope", "role": "editor"})
    assert bad.status_code == 422
    owner_role = client.post("/api/workspace/invitations", json={"email": "c@x.com", "role": "god"})
    assert owner_role.status_code == 422


def test_member_ids_must_be_uuids(api) -> None:
    client, roles, _ = api
    roles[WS] = "owner"
    r = client.patch("/api/workspace/members/1;drop", json={"role": "viewer"})
    assert r.status_code == 422


def test_last_owner_error_is_400(api, monkeypatch) -> None:
    client, roles, _ = api
    roles[WS] = "owner"

    def refuse(*a):
        raise main.accounts.LastOwnerError("A workspace needs at least one owner.")

    monkeypatch.setattr(main.accounts, "remove_member", refuse)
    r = client.delete(f"/api/workspace/members/{ALICE.user_id}")
    assert r.status_code == 400 and "owner" in r.json()["detail"]


def test_me_lists_workspaces_and_accepts_invites(api, monkeypatch) -> None:
    client, roles, _ = api
    roles[WS] = "viewer"
    monkeypatch.setattr(main.accounts, "accept_invitations", lambda c, who: [WS])
    body = client.get("/api/me").json()
    assert body["user"]["email"] == "alice@x.com"
    assert body["workspaces"][0]["workspace_id"] == WS and body["accepted_invitations"] == [WS]


# ---------------------------------------------------------------- nothing left open


def _dependency_calls(dependant) -> set:
    out = set()
    for d in dependant.dependencies:
        out.add(d.call)
        out |= _dependency_calls(d)
    return out


def test_every_route_requires_a_role() -> None:
    """Fails if someone adds a route and forgets access control."""
    guards = {auth.require_viewer, auth.require_editor, auth.require_owner}
    open_routes = []
    for route in main.app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api"):
            continue
        calls = _dependency_calls(route.dependant)
        if route.path in main.PUBLIC_ROUTES:
            continue
        if route.path in main.SIGNED_IN_ROUTES:
            assert auth.current_principal in calls, route.path
            continue
        if not calls & guards:
            open_routes.append(f"{sorted(route.methods)} {route.path}")
    assert not open_routes, f"Routes without a role check: {open_routes}"


def test_spending_and_approving_routes_need_editor() -> None:
    for route in main.app.routes:
        if (
            not isinstance(route, APIRoute)
            or route.path in main.PUBLIC_ROUTES | main.SIGNED_IN_ROUTES
        ):
            continue
        if {"POST", "PATCH", "DELETE"} & route.methods:
            calls = _dependency_calls(route.dependant)
            assert calls & {auth.require_editor, auth.require_owner}, route.path


# ---------------------------------------------------------------- sign-in turned off


def test_sign_in_off_runs_everything_as_the_local_owner():
    off = settings(auth_required=False)
    who = auth.current_principal(authorization=None, settings=off)
    assert who == auth.LOCAL_USER
    conn = FakeConn()
    access = auth.workspace_role(who=who, conn=conn, x_workspace_id=None, settings=off)
    assert access.role == "owner" and access.workspace_id == WS and not access.signed_in
    assert auth.require_editor(access) is access
    assert ("SET ROLE app_tenant", None) in conn.sql  # still scoped to one workspace


def test_sign_in_off_unknown_workspace_is_404():
    off = settings(auth_required=False)

    class NoWorkspaces(FakeConn):
        def execute(self, sql, params=None):
            return Rows([])

    with pytest.raises(HTTPException) as exc:
        auth.workspace_role(who=auth.LOCAL_USER, conn=NoWorkspaces(), x_workspace_id="nope",
                            settings=off)  # fmt: skip
    assert exc.value.status_code == 404


def test_sign_in_off_me_lists_every_workspace_as_owner(monkeypatch):
    every = [WorkspaceSummary(workspace_id=w, name="W", slug="w", org_name="O", role="owner")
             for w in (WS, OTHER_WS)]  # fmt: skip
    monkeypatch.setattr(main.accounts, "list_all_workspaces", lambda c: every)
    main.app.dependency_overrides[main.settings_dep] = lambda: settings(auth_required=False)
    main.app.dependency_overrides[main.db] = lambda: None
    try:
        body = TestClient(main.app).get("/api/me").json()
    finally:
        main.app.dependency_overrides.clear()
    assert body["auth_required"] is False
    assert [w["role"] for w in body["workspaces"]] == ["owner", "owner"]


def test_sign_in_off_team_routes_say_how_to_turn_it_on():
    local = Access(principal=auth.LOCAL_USER, workspace_id=WS, role="owner", signed_in=False)
    with pytest.raises(HTTPException) as exc:
        main._ws(local)
    assert exc.value.status_code == 404 and "AUTH_REQUIRED" in exc.value.detail


def test_auth_required_flag_parsing():
    from src.config import _flag

    assert _flag("true") and _flag(" ON ") and _flag("1")
    assert not _flag(None) and not _flag("") and not _flag("false")
