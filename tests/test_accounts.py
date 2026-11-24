"""Accounts engine: role ranks, email rules, invitations and the last-owner guard."""

from __future__ import annotations

import pytest

from src.accounts import InviteInput, Principal, normalise_email, role_allows
from src.accounts import repository as repo

WS = "11111111-1111-1111-1111-111111111111"
BOB = Principal(user_id="u-bob", email="bob@x.com", email_verified=True)


@pytest.mark.parametrize(
    "role,needed,ok",
    [("owner", "editor", True), ("editor", "editor", True), ("viewer", "editor", False),
     ("editor", "owner", False), ("viewer", "viewer", True), ("admin", "viewer", False)],
)  # fmt: skip
def test_role_ranks(role, needed, ok) -> None:
    assert role_allows(role, needed) is ok


def test_email_rules() -> None:
    assert normalise_email("  Bob@Example.COM ") == "bob@example.com"
    for bad in ["", "bob", "bob@", "@x.com", "a b@x.com", "x" * 250 + "@x.com"]:
        with pytest.raises(ValueError):
            normalise_email(bad)
    assert InviteInput(email="A@B.co").role == "viewer"


class Cursor:
    def __init__(self, rows=None, rowcount=0):
        self._rows, self.rowcount = rows or [], rowcount

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class FakeConn:
    """Answers queries by matching SQL text; records every statement."""

    def __init__(self, answers: dict[str, Cursor]):
        self.answers, self.sql, self.commits = answers, [], 0

    def execute(self, sql, params=None):
        self.sql.append((" ".join(sql.split()), params))
        for needle, cur in self.answers.items():
            if needle in sql:
                return cur
        return Cursor(rowcount=1)

    def commit(self):
        self.commits += 1


def owners(*rows):
    return {"FOR UPDATE": Cursor(list(rows))}


def test_cannot_demote_or_remove_the_last_owner() -> None:
    conn = FakeConn(owners(("u-bob", "owner"), ("u-cy", "editor")))
    with pytest.raises(repo.LastOwnerError):
        repo.change_role(conn, WS, BOB, "u-bob", "editor")
    with pytest.raises(repo.LastOwnerError):
        repo.remove_member(conn, WS, BOB, "u-bob")
    assert conn.commits == 0
    assert not any(s.startswith(("UPDATE", "DELETE")) for s, _ in conn.sql)


def test_can_demote_an_owner_when_another_remains() -> None:
    conn = FakeConn(owners(("u-bob", "owner"), ("u-cy", "owner")))
    assert repo.change_role(conn, WS, BOB, "u-bob", "editor") is True
    actions = [p[3] for s, p in conn.sql if s.startswith("INSERT INTO audit_log")]
    assert actions == ["member.role_changed"] and conn.commits == 1


def test_promoting_the_only_owner_is_allowed() -> None:
    conn = FakeConn(owners(("u-bob", "owner")))
    assert repo.change_role(conn, WS, BOB, "u-bob", "owner") is True


def test_invite_refuses_existing_member_and_is_audited() -> None:
    member = FakeConn({"SELECT 1 FROM memberships": Cursor([(1,)])})
    with pytest.raises(ValueError, match="already a member"):
        repo.invite(member, WS, BOB, "c@x.com", "viewer")
    fresh = FakeConn({"SELECT 1 FROM memberships": Cursor([])})
    repo.invite(fresh, WS, BOB, " C@X.com", "editor")
    insert = next(p for s, p in fresh.sql if s.startswith("INSERT INTO invitations"))
    assert insert == (WS, "c@x.com", "editor", "bob@x.com") and fresh.commits == 1


def test_unverified_email_cannot_accept_invitations() -> None:
    conn = FakeConn({})
    who = Principal(user_id="u", email="c@x.com", email_verified=False)
    assert repo.accept_invitations(conn, who) == [] and conn.sql == []


def test_verified_email_accepts_invitations() -> None:
    conn = FakeConn({"DELETE FROM invitations": Cursor([(WS, "editor")])})
    assert repo.accept_invitations(conn, BOB) == [WS]
    ins = next(p for s, p in conn.sql if s.startswith("INSERT INTO memberships"))
    assert ins == (WS, "u-bob", "bob@x.com", "editor") and conn.commits == 1


def test_only_one_workspace_until_data_is_scoped() -> None:
    conn = FakeConn({"count(*) FROM workspaces": Cursor([(1,)])})
    with pytest.raises(ValueError, match="P1b"):
        repo.create_workspace(conn, "Org", "W", "w-1", "configs/x.yaml", "a@x.com")
