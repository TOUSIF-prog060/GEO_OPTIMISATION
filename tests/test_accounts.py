"""Accounts engine: role ranks, email rules, invitations and the last-owner guard."""

from __future__ import annotations

import pytest

from src.accounts import InviteInput, NewWorkspaceInput, Principal, normalise_email, role_allows
from src.accounts import repository as repo
from src.config import Brand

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


def _brands(*names: str):
    return [Brand(name=n, is_target=i == 0, aliases=[n]) for i, n in enumerate(names)]


def test_new_workspace_input_checks_brands_and_slug() -> None:
    inp = NewWorkspaceInput(name="Lakmé India", brands=_brands("Lakmé", "Maybelline"))
    assert inp.slug == "lakm-india" and inp.market == "IN"
    with pytest.raises(ValueError, match="exactly one"):
        NewWorkspaceInput(name="W", brands=[Brand(name="A", aliases=["A"])])
    with pytest.raises(ValueError, match="unique"):
        NewWorkspaceInput(name="W", brands=_brands("A", "a"))
    with pytest.raises(ValueError, match="Slug"):
        NewWorkspaceInput(name="W", slug="Bad Slug!", brands=_brands("A"))


def test_create_workspace_for_adds_brands_and_owner() -> None:
    conn = FakeConn({
        "INSERT INTO organizations": Cursor([("org-1",)]),
        "INSERT INTO workspaces": Cursor([(WS,)]),
        "SELECT 1 FROM workspaces": Cursor([]),
    })  # fmt: skip
    inp = NewWorkspaceInput(name="Nykaa watch", brands=_brands("Nykaa", "Tira"))
    assert repo.create_workspace_for(conn, BOB, inp) == WS
    brand_rows = [p for s, p in conn.sql if s.startswith("INSERT INTO brands")]
    assert [r[:2] for r in brand_rows] == [(WS, "Nykaa"), (WS, "Tira")]
    member = next(p for s, p in conn.sql if s.startswith("INSERT INTO memberships"))
    assert member == (WS, "u-bob", "bob@x.com") and conn.commits == 1


def test_create_workspace_for_rejects_a_taken_slug() -> None:
    conn = FakeConn({"SELECT 1 FROM workspaces": Cursor([(1,)])})
    inp = NewWorkspaceInput(name="W", slug="taken", brands=_brands("A"))
    with pytest.raises(ValueError, match="taken"):
        repo.create_workspace_for(conn, BOB, inp)


def test_create_workspace_for_without_sign_in_adds_no_membership() -> None:
    conn = FakeConn({
        "INSERT INTO organizations": Cursor([("org-1",)]),
        "INSERT INTO workspaces": Cursor([(WS,)]),
        "SELECT 1 FROM workspaces": Cursor([]),
    })  # fmt: skip
    repo.create_workspace_for(conn, BOB, NewWorkspaceInput(name="W", brands=_brands("A")),
                              add_owner=False)  # fmt: skip
    assert not any(s.startswith("INSERT INTO memberships") for s, _ in conn.sql)
