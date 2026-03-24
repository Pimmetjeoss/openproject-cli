"""Activity (change history) and comment management for OpenProject.

Activities record every change made to a work package and allow
adding comments for collaboration.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _extract_id_from_href,
    _link_href,
    _link_title,
)


def list_activities(session: Session, wp_id: int) -> list[dict]:
    """List all activities (changes + comments) for a work package."""
    activities = session.api.list_activities(wp_id)
    return [_summarize_activity(a) for a in activities]


def add_comment(session: Session, wp_id: int, comment: str) -> dict:
    """Add a comment to a work package."""
    activity = session.api.add_comment(wp_id, comment)
    return _summarize_activity(activity)


def _summarize_activity(activity: dict) -> dict:
    """Extract key fields from a HAL+JSON activity."""
    comment_raw = ""
    comment = activity.get("comment")
    if isinstance(comment, dict):
        comment_raw = comment.get("raw", "")
    elif isinstance(comment, str):
        comment_raw = comment

    details = activity.get("details", [])
    changes = []
    for d in details:
        if isinstance(d, dict):
            changes.append(d.get("raw", ""))
        elif isinstance(d, str):
            changes.append(d)

    return {
        "id": activity.get("id"),
        "type": activity.get("_type", "Activity"),
        "comment": comment_raw,
        "changes": changes,
        "version": activity.get("version"),
        "user_id": _extract_id_from_href(_link_href(activity, "user")),
        "user_name": _link_title(activity, "user"),
        "created_at": activity.get("createdAt"),
    }
