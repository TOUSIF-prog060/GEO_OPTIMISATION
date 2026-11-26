"""Create the first organisation and workspace, and invite its owner.

    python scripts/bootstrap_workspace.py --owner you@company.com
    python scripts/bootstrap_workspace.py --owner you@company.com --org "Sephora India" \
        --name "Sephora India pilot" --slug sephora-india-pilot

The owner then creates an account with that email on the sign-in page and confirms it; the
invitation turns into owner access on their first sign-in. Run migrations first
(python -m src.db).
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.accounts import Principal  # noqa: E402
from src.accounts import repository as accounts  # noqa: E402
from src.config import DEFAULT_CONFIG_PATH, ROOT_DIR, load_project_config  # noqa: E402
from src.db import get_conn  # noqa: E402


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cfg = load_project_config()
    target = cfg.target.name
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--owner", required=True, help="email of the first owner")
    ap.add_argument("--org", default=target)
    ap.add_argument("--name", default=f"{target} pilot")
    ap.add_argument("--slug", default=f"{target.lower().replace(' ', '-')}-pilot")
    args = ap.parse_args()

    config_path = str(DEFAULT_CONFIG_PATH.relative_to(ROOT_DIR)).replace("\\", "/")
    try:
        with get_conn() as conn:
            row = conn.execute(
                "SELECT workspace_id::text FROM workspaces WHERE slug = %s", (args.slug,)
            ).fetchone()
            if row:  # migration 009 creates the pilot workspace; invite its owner
                ws = row[0]
                bootstrap = Principal(user_id=str(UUID(int=0)), email="bootstrap")
                accounts.invite(conn, ws, bootstrap, args.owner, "owner")
                print(f"Workspace '{args.slug}' exists ({ws}); {args.owner} invited as owner.")
            else:
                ws = accounts.create_workspace(conn, args.org, args.name, args.slug,
                                               config_path, args.owner)  # fmt: skip
                print(f"Workspace '{args.name}' created ({ws}). Add its brands on Settings.")
    except ValueError as exc:
        logging.error("%s", exc)
        return 1
    print("Next: sign up on the sign-in page with the owner email and confirm it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
