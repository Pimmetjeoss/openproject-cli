"""Watcher management for OpenProject work packages.

Watchers receive notifications about changes to a work package.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _extract_id_from_href,
    _link_href,
    _link_title,
)


def list_watchers(session: Session, wp_id: int) -> list[dict]:
    """List all watchers for a work package."""
    watchers = session.api.list_watchers(wp_id)
    return [_summarize_watcher(w) for w in watchers]


def add_watcher(session: Session, wp_id: int, user_id: int) -> dict:
    """Add a user as a watcher on a work package."""
    session.api.add_watcher(wp_id, user_id)
    return {"added": True, "wp_id": wp_id, "user_id": user_id}


def remove_watcher(session: Session, wp_id: int, user_id: int) -> dict:
    """Remove a user from the watchers of a work package."""
    session.api.remove_watcher(wp_id, user_id)
    return {"removed": True, "wp_id": wp_id, "user_id": user_id}


def _summarize_watcher(user: dict) -> dict:
    """Extract key fields from a HAL+JSON watcher (user) resource."""
    return {
        "id": user.get("id"),
        "login": user.get("login", ""),
        "name": user.get("name"),
        "first_name": user.get("firstName"),
        "last_name": user.get("lastName"),
        "email": user.get("email"),
        "status": user.get("status"),
    }
