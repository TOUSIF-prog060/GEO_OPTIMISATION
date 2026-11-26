"""Sign-in and access checks for every API request.

1. `current_principal` reads the `Authorization: Bearer <token>` header and asks Supabase Auth
   who the token belongs to (`GET /auth/v1/user`). The server-side check also catches signed-out
   or deleted users, which a local signature check would miss. Answers are cached for a short
   time, keyed by a hash of the token, so most requests make no network call.
2. `workspace_role` finds the workspace (header `X-Workspace-Id`, or the person's only one)
   and their role in it.
3. `viewer`, `editor` and `owner` turn that into a yes or no for a route.

Sign-in is optional. With AUTH_REQUIRED unset or false (the default, for local use and
demos) every request runs as one local owner and none of the checks above apply. Set
AUTH_REQUIRED=true for any deployment other people can reach.
"""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from uuid import UUID

import httpx
import psycopg
from fastapi import Depends, Header, HTTPException

from src import tenancy
from src.accounts import Access, Principal, Role, role_allows
from src.accounts import repository as accounts
from src.api.deps import db, settings_dep
from src.config import Settings

logger = logging.getLogger(__name__)

CACHE_TTL_S = 60.0
CACHE_MAX = 5000


class _TokenCache:
    def __init__(self) -> None:
        self._data: dict[str, tuple[float, Principal]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Principal | None:
        with self._lock:
            hit = self._data.get(key)
            if not hit:
                return None
            expires, who = hit
            if expires < time.monotonic():
                del self._data[key]
                return None
            return who

    def put(self, key: str, who: Principal) -> None:
        with self._lock:
            if len(self._data) >= CACHE_MAX:  # drop expired first, then the oldest
                now = time.monotonic()
                for k in [k for k, (e, _) in self._data.items() if e < now] or list(self._data)[
                    :500
                ]:
                    self._data.pop(k, None)
            self._data[key] = (time.monotonic() + CACHE_TTL_S, who)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


token_cache = _TokenCache()


def _bearer(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Sign in required.", headers={"WWW-Authenticate": "Bearer"})
    token = authorization[7:].strip()
    if not token or len(token) > 8192:
        raise HTTPException(401, "Sign in required.", headers={"WWW-Authenticate": "Bearer"})
    return token


def verify_token(token: str, settings: Settings, client: httpx.Client | None = None) -> Principal:
    """Ask Supabase Auth whose token this is. Raises 401 if it is not valid."""
    key = hashlib.sha256(token.encode()).hexdigest()
    cached = token_cache.get(key)
    if cached:
        return cached
    if not settings.supabase_url or not settings.supabase_publishable_key:
        logger.error("SUPABASE_URL / SUPABASE_PUBLISHABLE_KEY not set; cannot check sign-ins")
        raise HTTPException(503, "Sign-in is not configured on the server.")
    url = settings.supabase_url.rstrip("/") + "/auth/v1/user"
    headers = {"apikey": settings.supabase_publishable_key, "Authorization": f"Bearer {token}"}
    try:
        if client is None:
            with httpx.Client(timeout=10) as c:
                resp = c.get(url, headers=headers)
        else:
            resp = client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        logger.exception("Supabase Auth unreachable")
        raise HTTPException(503, "Sign-in service unreachable. Try again shortly.") from exc
    if resp.status_code in (401, 403):
        raise HTTPException(401, "Your session has expired. Sign in again.")
    if resp.status_code != 200:
        logger.error("Supabase Auth returned %s", resp.status_code)
        raise HTTPException(503, "Sign-in service error. Try again shortly.")
    data = resp.json()
    if not data.get("id") or not data.get("email"):
        raise HTTPException(401, "This account has no email address.")
    who = Principal(
        user_id=data["id"],
        email=str(data["email"]).lower(),
        email_verified=bool(data.get("email_confirmed_at") or data.get("confirmed_at")),
    )
    token_cache.put(key, who)
    return who


_Cfg = Depends(settings_dep)
_DB = Depends(db)

# Who requests run as when sign-in is off. The all-zero id is a valid uuid, so audit rows
# still record "the local user" rather than failing.
LOCAL_USER = Principal(
    user_id="00000000-0000-0000-0000-000000000000", email="local user", email_verified=True
)


def current_principal(
    authorization: str | None = Header(None),
    settings: Settings = _Cfg,
) -> Principal:
    if not settings.auth_required:
        return LOCAL_USER
    return verify_token(_bearer(authorization), settings)


_Who = Depends(current_principal)


def workspace_role(
    who: Principal = _Who,
    conn: psycopg.Connection = _DB,
    x_workspace_id: str | None = Header(None),
    settings: Settings = _Cfg,
) -> Access:
    """The workspace for this request and the person's role in it. The request's database
    connection is then scoped to that workspace (src/tenancy.py)."""
    access = _resolve_access(who, conn, x_workspace_id, settings)
    tenancy.enter(conn, access.workspace_id)
    return access


def _resolve_access(
    who: Principal, conn: psycopg.Connection, x_workspace_id: str | None, settings: Settings
) -> Access:
    if not settings.auth_required:
        try:
            ws = tenancy.resolve_workspace(conn, x_workspace_id)
        except (LookupError, ValueError) as exc:
            raise HTTPException(404, str(exc)) from exc
        return Access(principal=who, workspace_id=ws, role="owner", signed_in=False)
    if x_workspace_id:
        try:
            x_workspace_id = str(UUID(x_workspace_id))
        except ValueError:
            x_workspace_id = None
        role = accounts.get_role(conn, x_workspace_id, who.user_id) if x_workspace_id else None
        if not role or not x_workspace_id:
            # Same answer for "does not exist" and "not yours", so ids cannot be probed.
            raise HTTPException(403, "You do not have access to this workspace.")
        return Access(principal=who, workspace_id=x_workspace_id, role=role)
    mine = accounts.list_workspaces_for(conn, who.user_id)
    if len(mine) == 1:
        return Access(principal=who, workspace_id=mine[0].workspace_id, role=mine[0].role)
    if not mine:
        raise HTTPException(403, "You have not been added to a workspace yet.")
    raise HTTPException(400, "Choose a workspace (X-Workspace-Id header).")


_Access = Depends(workspace_role)


def _needs(role: Role):
    def check(access: Access = _Access) -> Access:
        if not role_allows(access.role, role):
            raise HTTPException(403, f"This needs the {role} role; you are a {access.role}.")
        return access

    check.__name__ = f"require_{role}"
    return check


require_viewer = _needs("viewer")
require_editor = _needs("editor")
require_owner = _needs("owner")

Viewer = Depends(require_viewer)
Editor = Depends(require_editor)
Owner = Depends(require_owner)

SignedIn = _Who
