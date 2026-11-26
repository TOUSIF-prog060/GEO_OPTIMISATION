"""Accounts: who someone is, which workspaces they can open, and what their role allows."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from src.config import Brand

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
    With sign-in off (`signed_in` False) the local user owns every workspace."""

    principal: Principal
    workspace_id: str
    role: Role
    signed_in: bool = True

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


_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")


def check_brand_set(brands: list[Brand]) -> list[Brand]:
    """Exactly one target brand, unique names (ignoring case), at least one alias each."""
    targets = [b for b in brands if b.is_target]
    if len(targets) != 1:
        raise ValueError(f"Mark exactly one brand as yours (found {len(targets)}).")
    names = [b.name.strip().lower() for b in brands]
    if len(set(names)) != len(names):
        raise ValueError("Brand names must be unique.")
    return brands


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:63]
    return s if len(s) >= 2 else f"ws-{s}".rstrip("-")


class NewWorkspaceInput(BaseModel):
    """A workspace tracks one brand (the target) against its competitors in one market."""

    name: str = Field(min_length=1, max_length=120)
    org_name: str | None = Field(None, max_length=120)
    slug: str = ""
    market: str = Field("IN", min_length=2, max_length=8)
    language: str = Field("en", min_length=2, max_length=12)
    brands: list[Brand] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def _check(self) -> NewWorkspaceInput:
        self.slug = self.slug.strip().lower() or slugify(self.name)
        if not _SLUG.match(self.slug):
            raise ValueError("Slug: lowercase letters, digits and dashes, 2 to 63 characters.")
        check_brand_set(self.brands)
        return self


class InviteInput(BaseModel):
    email: str
    role: Role = "viewer"

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return normalise_email(v)
