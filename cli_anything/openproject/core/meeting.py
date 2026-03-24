"""Meeting management for OpenProject.

Meetings enable team collaboration with agendas and minutes.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _extract_id_from_href,
    _link_href,
    _link_title,
)


def list_meetings(
    session: Session,
    project_ref: str | None = None,
) -> list[dict]:
    """List meetings, optionally filtered by project."""
    project_id = None
    if project_ref:
        project_id = session.api.resolve_project_id(project_ref)
    meetings = session.api.list_meetings(project_id=project_id)
    return [_summarize_meeting(m) for m in meetings]


def get_meeting(session: Session, meeting_id: int) -> dict:
    """Get meeting details."""
    m = session.api.get_meeting(meeting_id)
    return _summarize_meeting(m)


def create_meeting(
    session: Session,
    project_ref: str,
    title: str,
    start_time: str,
    duration: float = 1.0,
    location: str = "",
) -> dict:
    """Create a meeting in a project.

    Args:
        project_ref: Project identifier or numeric ID.
        title: Meeting title.
        start_time: ISO 8601 datetime for the meeting start.
        duration: Duration in hours (default 1.0).
        location: Optional meeting location.
    """
    project_id = session.api.resolve_project_id(project_ref)
    m = session.api.create_meeting(
        project_id=project_id,
        title=title,
        start_time=start_time,
        duration=duration,
        location=location,
    )
    return _summarize_meeting(m)


def delete_meeting(session: Session, meeting_id: int) -> dict:
    """Delete a meeting."""
    session.api.delete_meeting(meeting_id)
    return {"deleted": True, "meeting_id": meeting_id}


def _summarize_meeting(m: dict) -> dict:
    """Extract key fields from a HAL+JSON meeting."""
    return {
        "id": m.get("id"),
        "title": m.get("title"),
        "meeting_type": m.get("_type"),
        "start_time": m.get("startTime"),
        "duration": m.get("duration"),
        "location": m.get("location"),
        "project_id": _extract_id_from_href(_link_href(m, "project")),
        "project_name": _link_title(m, "project"),
        "author_name": _link_title(m, "author"),
        "created_at": m.get("createdAt"),
    }
