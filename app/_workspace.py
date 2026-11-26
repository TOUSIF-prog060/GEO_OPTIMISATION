"""Legacy Streamlit UI: scope each page run to one workspace (src/tenancy.py).

Uses the WORKSPACE env var (id or slug), else the oldest workspace. The Next.js dashboard is
the main UI; this one is retired in production plan P3.
"""

from __future__ import annotations

import os

import streamlit as st

from src import tenancy
from src.db import get_conn


@st.cache_resource
def _workspace_id() -> str:
    with get_conn() as conn:
        return tenancy.resolve_workspace(conn, os.getenv("WORKSPACE") or None)


def enter() -> str:
    """Call at the top of every page: later get_conn() calls in this run are scoped."""
    ws = _workspace_id()
    tenancy._current.set(ws)  # Streamlit runs each page in its own thread; no reset needed
    return ws
