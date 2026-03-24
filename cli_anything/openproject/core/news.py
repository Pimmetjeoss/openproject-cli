"""News management for OpenProject.

News items communicate project updates to team members.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _extract_id_from_href,
    _link_href,
    _link_title,
)


def list_news(
    session: Session,
    project_ref: str | None = None,
) -> list[dict]:
    """List news items, optionally filtered by project."""
    project_id = None
    if project_ref:
        project_id = session.api.resolve_project_id(project_ref)
    news = session.api.list_news(project_id=project_id)
    return [_summarize_news(n) for n in news]


def get_news(session: Session, news_id: int) -> dict:
    """Get news item details."""
    n = session.api.get_news(news_id)
    return _summarize_news(n)


def create_news(
    session: Session,
    project_ref: str,
    title: str,
    summary: str = "",
    description: str = "",
) -> dict:
    """Create a news item in a project.

    Args:
        project_ref: Project identifier or numeric ID.
        title: News title.
        summary: Short summary text.
        description: Full description / body text.
    """
    project_id = session.api.resolve_project_id(project_ref)
    n = session.api.create_news(
        project_id=project_id,
        title=title,
        summary=summary,
        description=description,
    )
    return _summarize_news(n)


def _summarize_news(n: dict) -> dict:
    """Extract key fields from a HAL+JSON news item."""
    desc_raw = ""
    desc = n.get("description")
    if isinstance(desc, dict):
        desc_raw = desc.get("raw", "")
    elif isinstance(desc, str):
        desc_raw = desc

    return {
        "id": n.get("id"),
        "title": n.get("title"),
        "summary": n.get("summary", ""),
        "description": desc_raw,
        "project_id": _extract_id_from_href(_link_href(n, "project")),
        "project_name": _link_title(n, "project"),
        "author_name": _link_title(n, "author"),
        "created_at": n.get("createdAt"),
    }
