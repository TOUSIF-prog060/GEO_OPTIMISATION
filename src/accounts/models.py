"""Accounts: who someone is, which workspaces they can open, and what their role allows."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, field_validator

Role = Literal["viewer", "editor", "owner"]

# Each role can do everything the roles before it can.
ROLE_RANK: dict[str, int] = {"viewer": 0, "editor": 1, "owner": 2}

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def role_allows(role: str, needed: Role) -> bool:
    """True if `role` is at least `needed`. Unknown roles allow nothing."""
    return role in ROLE_RANK and ROLE_RANK[role] >= ROLE_RANK[needed]


def normalise_email(email: str) -> str:
    e = email.strip().lower()
    if not _EMAIL.match(e) or len(e) > 254:
        raise ValueError(f"Not a valid email address: {email!r}")
    return e


class Principal(BaseModel):
    """A signed-in person, as confirmed by Supabase Auth."""

    user_id: str
    email: str
    email_verified: bool = False


class WorkspaceSummary(BaseModel):
    workspace_id: str
    name: str
    slug: str
    org_name: str
    role: Role


class Access(BaseModel):
    """The result of an access check: this person, in this workspace, with this role.
    `workspace_id` is None when sign-in is off (one local owner, no workspaces)."""

    principal: Principal
    workspace_id: str | None
    role: Role

    def can(self, needed: Role) -> bool:
        return role_allows(self.role, needed)


class Member(BaseModel):
    user_id: str
    email: str
    role: Role
    created_at: str


class Invitation(BaseModel):
    email: str
    role: Role
    invited_by: str
    created_at: str


class InviteInput(BaseModel):
    email: str
    role: Role = "viewer"

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return normalise_email(v)
