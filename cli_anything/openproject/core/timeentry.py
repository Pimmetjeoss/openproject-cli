"""Time entry management for OpenProject.

Track actual time spent on work packages — essential for
velocity tracking, resource utilization, and cost analysis.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from typing import Any

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _extract_id_from_href,
    _link_href,
    _link_title,
    _parse_duration_to_hours,
    _hours_to_duration,
)


def list_time_entries(
    session: Session,
    wp_id: int | None = None,
) -> list[dict]:
    """List time entries, optionally filtered by work package."""
    entries = session.api.list_time_entries(wp_id=wp_id)
    return [_summarize_time_entry(e) for e in entries]


def log_time(
    session: Session,
    wp_id: int,
    hours: float,
    spent_on: str,
    comment: str = "",
) -> dict:
    """Log time spent on a work package.

    Args:
        wp_id: Work package ID.
        hours: Hours spent (e.g., 2.5).
        spent_on: Date in YYYY-MM-DD format.
        comment: Optional comment.
    """
    duration = _hours_to_duration(hours)
    entry = session.api.create_time_entry(
        wp_id=wp_id,
        hours=duration,
        spent_on=spent_on,
        comment=comment,
    )
    return _summarize_time_entry(entry)


def update_time_entry(
    session: Session,
    time_entry_id: int,
    hours: float | None = None,
    spent_on: str | None = None,
    comment: str | None = None,
) -> dict:
    """Update an existing time entry."""
    fields: dict[str, Any] = {}
    if hours is not None:
        fields["hours"] = _hours_to_duration(hours)
    if spent_on is not None:
        fields["spentOn"] = spent_on
    if comment is not None:
        fields["comment"] = {"raw": comment}
    entry = session.api.update_time_entry(time_entry_id, **fields)
    return _summarize_time_entry(entry)


def delete_time_entry(session: Session, time_entry_id: int) -> dict:
    """Delete a time entry."""
    session.api.delete_time_entry(time_entry_id)
    return {"deleted": True, "time_entry_id": time_entry_id}


def get_time_summary(
    session: Session,
    wp_id: int | None = None,
) -> dict:
    """Get summary of time entries: total logged, by user, by WP."""
    entries = list_time_entries(session, wp_id=wp_id)

    total_hours = sum(e["hours"] for e in entries)
    by_user: dict[str, float] = {}
    by_wp: dict[str, float] = {}

    for e in entries:
        user = e.get("user_name") or f"User {e.get('user_id', '?')}"
        wp = e.get("wp_subject") or f"WP {e.get('wp_id', '?')}"
        by_user[user] = by_user.get(user, 0.0) + e["hours"]
        by_wp[wp] = by_wp.get(wp, 0.0) + e["hours"]

    return {
        "total_entries": len(entries),
        "total_hours": total_hours,
        "by_user": [{"user": k, "hours": v} for k, v in sorted(by_user.items(), key=lambda x: -x[1])],
        "by_wp": [{"work_package": k, "hours": v} for k, v in sorted(by_wp.items(), key=lambda x: -x[1])],
    }


def _summarize_time_entry(entry: dict) -> dict:
    """Extract key fields from a HAL+JSON time entry."""
    return {
        "id": entry.get("id"),
        "hours": _parse_duration_to_hours(entry.get("hours")),
        "hours_raw": entry.get("hours"),
        "comment": _extract_comment(entry),
        "spent_on": entry.get("spentOn"),
        "wp_id": _extract_id_from_href(_link_href(entry, "workPackage")),
        "wp_subject": _link_title(entry, "workPackage"),
        "user_id": _extract_id_from_href(_link_href(entry, "user")),
        "user_name": _link_title(entry, "user"),
        "created_at": entry.get("createdAt"),
    }


def _extract_comment(entry: dict) -> str:
    """Extract comment text from a time entry."""
    comment = entry.get("comment")
    if isinstance(comment, dict):
        return comment.get("raw", "")
    if isinstance(comment, str):
        return comment
    return ""
