"""Category management for OpenProject.

Categories classify work packages by functional area within a project
(e.g., "Electrical", "Mechanical", "Software").
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from cli_anything.openproject.core.session import Session


def list_categories(
    session: Session,
    project_ref: str,
) -> list[dict]:
    """List categories for a project."""
    project_id = session.api.resolve_project_id(project_ref)
    cats = session.api.list_categories(project_id)
    return [_summarize_category(c) for c in cats]


def create_category(
    session: Session,
    project_ref: str,
    name: str,
) -> dict:
    """Create a category in a project."""
    project_id = session.api.resolve_project_id(project_ref)
    cat = session.api.create_category(project_id, name)
    return _summarize_category(cat)


def _summarize_category(cat: dict) -> dict:
    """Extract key fields from a HAL+JSON category."""
    return {
        "id": cat.get("id"),
        "name": cat.get("name"),
    }
