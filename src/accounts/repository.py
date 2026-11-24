"""Database access for workspaces, memberships, invitations and the audit log."""

from __future__ import annotations

import logging
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from src.accounts.models import (
    Invitation,
    Member,
    Principal,
    Role,
    WorkspaceSummary,
    normalise_email,
)

logger = logging.getLogger(__name__)


class LastOwnerError(ValueError):
    """Raised when a change would leave a workspace without an owner."""


def list_workspaces_for(conn: psycopg.Connection, user_id: str) -> list[WorkspaceSummary]:
    rows = conn.execute(
        """
        SELECT w.workspace_id::text, w.name, w.slug, o.name, m.role
        FROM memberships m
        JOIN workspaces w USING (workspace_id)
        JOIN organizations o USING (org_id)
        WHERE m.user_id = %s
        ORDER BY w.name
        """,
        (user_id,),
    ).fetchall()
    return [
        WorkspaceSummary(workspace_id=r[0], name=r[1], slug=r[2], org_name=r[3], role=r[4])
        for r in rows
    ]


def get_role(conn: psycopg.Connection, workspace_id: str, user_id: str) -> Role | None:
    row = conn.execute(
        "SELECT role FROM memberships WHERE workspace_id = %s AND user_id = %s",
        (workspace_id, user_id),
    ).fetchone()
    return row[0] if row else None


def accept_invitations(conn: psycopg.Connection, who: Principal) -> list[str]:
    """Turn pending invitations for this email into memberships. Only for verified emails,
    so nobody can claim an invite by signing up with someone else's unconfirmed address."""
    if not who.email_verified:
        return []
    email = normalise_email(who.email)
    rows = conn.execute(
        "DELETE FROM invitations WHERE email = %s RETURNING workspace_id::text, role",
        (email,),
    ).fetchall()
    for ws, role in rows:
        conn.execute(
            """
            INSERT INTO memberships (workspace_id, user_id, email, role)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (workspace_id, user_id) DO NOTHING
            """,
            (ws, who.user_id, email, role),
        )
        record(conn, ws, who, "invitation.accepted", email, {"role": role})
    conn.commit()
    return [r[0] for r in rows]


def list_members(conn: psycopg.Connection, workspace_id: str) -> list[Member]:
    rows = conn.execute(
        """
        SELECT user_id::text, email, role, created_at::text FROM memberships
        WHERE workspace_id = %s ORDER BY role DESC, email
        """,
        (workspace_id,),
    ).fetchall()
    return [Member(user_id=r[0], email=r[1], role=r[2], created_at=r[3]) for r in rows]


def list_invitations(conn: psycopg.Connection, workspace_id: str) -> list[Invitation]:
    rows = conn.execute(
        """
        SELECT email, role, invited_by, created_at::text FROM invitations
        WHERE workspace_id = %s ORDER BY created_at DESC
        """,
        (workspace_id,),
    ).fetchall()
    return [Invitation(email=r[0], role=r[1], invited_by=r[2], created_at=r[3]) for r in rows]


def invite(
    conn: psycopg.Connection, workspace_id: str, by: Principal, email: str, role: Role
) -> None:
    email = normalise_email(email)
    existing = conn.execute(
        "SELECT 1 FROM memberships WHERE workspace_id = %s AND lower(email) = %s",
        (workspace_id, email),
    ).fetchone()
    if existing:
        raise ValueError(f"{email} is already a member of this workspace.")
    conn.execute(
        """
        INSERT INTO invitations (workspace_id, email, role, invited_by)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (workspace_id, email) DO UPDATE SET role = EXCLUDED.role
        """,
        (workspace_id, email, role, by.email),
    )
    record(conn, workspace_id, by, "invitation.created", email, {"role": role})
    conn.commit()


def cancel_invitation(
    conn: psycopg.Connection, workspace_id: str, by: Principal, email: str
) -> bool:
    email = normalise_email(email)
    cur = conn.execute(
        "DELETE FROM invitations WHERE workspace_id = %s AND email = %s", (workspace_id, email)
    )
    if cur.rowcount:
        record(conn, workspace_id, by, "invitation.cancelled", email)
    conn.commit()
    return bool(cur.rowcount)


def _owners_after(
    conn: psycopg.Connection, workspace_id: str, user_id: str, new_role: str | None
) -> int:
    # Lock the workspace's memberships so two owners demoting each other at once cannot both win.
    rows = conn.execute(
        "SELECT user_id::text, role FROM memberships WHERE workspace_id = %s FOR UPDATE",
        (workspace_id,),
    ).fetchall()
    others = sum(1 for uid, role in rows if role == "owner" and uid != user_id)
    return others + (1 if new_role == "owner" else 0)


def change_role(
    conn: psycopg.Connection, workspace_id: str, by: Principal, user_id: str, role: Role
) -> bool:
    if _owners_after(conn, workspace_id, user_id, role) == 0:
        raise LastOwnerError("A workspace needs at least one owner.")
    cur = conn.execute(
        "UPDATE memberships SET role = %s WHERE workspace_id = %s AND user_id = %s",
        (role, workspace_id, user_id),
    )
    if cur.rowcount:
        record(conn, workspace_id, by, "member.role_changed", user_id, {"role": role})
    conn.commit()
    return bool(cur.rowcount)


def remove_member(conn: psycopg.Connection, workspace_id: str, by: Principal, user_id: str) -> bool:
    if _owners_after(conn, workspace_id, user_id, None) == 0:
        raise LastOwnerError("A workspace needs at least one owner.")
    cur = conn.execute(
        "DELETE FROM memberships WHERE workspace_id = %s AND user_id = %s",
        (workspace_id, user_id),
    )
    if cur.rowcount:
        record(conn, workspace_id, by, "member.removed", user_id)
    conn.commit()
    return bool(cur.rowcount)


def record(
    conn: psycopg.Connection,
    workspace_id: str | None,
    who: Principal | None,
    action: str,
    target: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    """Append to the audit log, in the caller's transaction. If the audit write fails the
    action fails with it: an approval or role change must never happen unrecorded."""
    try:
        conn.execute(
            """
            INSERT INTO audit_log (workspace_id, user_id, email, action, target, detail)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (workspace_id, who.user_id if who else None, who.email if who else None,
             action, target, Jsonb(detail or {})),
        )  # fmt: skip
    except psycopg.Error:
        logger.exception("Audit write failed: %s %s", action, target)
        raise


def list_audit(
    conn: psycopg.Connection, workspace_id: str, limit: int = 100
) -> list[dict[str, Any]]:
    cur = conn.execute(
        """
        SELECT at::text, email, action, target, detail FROM audit_log
        WHERE workspace_id = %s ORDER BY at DESC LIMIT %s
        """,
        (workspace_id, limit),
    )
    cols = [d.name for d in cur.description or []]
    return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]


def count_workspaces(conn: psycopg.Connection) -> int:
    row = conn.execute("SELECT count(*) FROM workspaces").fetchone()
    return row[0] if row else 0


def create_workspace(
    conn: psycopg.Connection, org_name: str, name: str, slug: str, config_path: str,
    owner_email: str,
) -> str:  # fmt: skip
    """Create an organisation and workspace and invite its first owner. Returns workspace_id.

    P1a guard: until P1b scopes every data table by workspace, a second workspace would see the
    first one's data, so only one workspace may exist."""
    if count_workspaces(conn) >= 1:
        raise ValueError(
            "A workspace already exists. More than one needs per-workspace data scoping (P1b)."
        )
    email = normalise_email(owner_email)
    org = conn.execute(
        "INSERT INTO organizations (name) VALUES (%s) RETURNING org_id::text", (org_name,)
    ).fetchone()
    ws = conn.execute(
        """
        INSERT INTO workspaces (org_id, name, slug, config_path)
        VALUES (%s, %s, %s, %s) RETURNING workspace_id::text
        """,
        (org[0] if org else None, name, slug, config_path),
    ).fetchone()
    workspace_id = ws[0] if ws else ""
    conn.execute(
        "INSERT INTO invitations (workspace_id, email, role, invited_by) "
        "VALUES (%s, %s, 'owner', 'bootstrap')",
        (workspace_id, email),
    )
    record(conn, workspace_id, None, "workspace.created", name, {"owner_invited": email})
    conn.commit()
    return workspace_id
