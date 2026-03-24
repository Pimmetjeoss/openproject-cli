"""Project CRUD operations for OpenProject.

All functions take a Session and return new dicts (immutable pattern).
"""

from __future__ import annotations

from typing import Any

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _link_href,
    _link_title,
)


def list_projects(session: Session) -> list[dict]:
    """List all projects with summary info."""
    projects = session.api.list_projects()
    return [_summarize_project(p) for p in projects]


def get_project(session: Session, project_ref: str) -> dict:
    """Get full project details by ID or identifier."""
    pid = session.api.resolve_project_id(project_ref)
    proj = session.api.get_project(pid)
    return _summarize_project(proj)


def create_project(
    session: Session,
    name: str,
    identifier: str | None = None,
    description: str = "",
    public: bool = False,
    parent_id: int | None = None,
) -> dict:
    """Create a new project."""
    proj = session.api.create_project(
        name=name,
        identifier=identifier,
        description=description,
        public=public,
        parent_id=parent_id,
    )
    return _summarize_project(proj)


def update_project(
    session: Session,
    project_ref: str,
    name: str | None = None,
    description: str | None = None,
    public: bool | None = None,
) -> dict:
    """Update a project. Only provided fields are changed."""
    pid = session.api.resolve_project_id(project_ref)
    fields: dict[str, Any] = {}
    if name is not None:
        fields["name"] = name
    if description is not None:
        fields["description"] = {"raw": description}
    if public is not None:
        fields["public"] = public
    proj = session.api.update_project(pid, **fields)
    return _summarize_project(proj)


def delete_project(session: Session, project_ref: str) -> dict:
    """Delete a project by ID or identifier."""
    pid = session.api.resolve_project_id(project_ref)
    session.api.delete_project(pid)
    return {"deleted": True, "project_id": pid}


def _summarize_project(proj: dict) -> dict:
    """Extract key fields from a HAL+JSON project response."""
    desc_raw = ""
    desc = proj.get("description")
    if isinstance(desc, dict):
        desc_raw = desc.get("raw", "")
    elif isinstance(desc, str):
        desc_raw = desc
    return {
        "id": proj.get("id"),
        "identifier": proj.get("identifier"),
        "name": proj.get("name"),
        "description": desc_raw,
        "active": proj.get("active"),
        "public": proj.get("public"),
        "status": _link_title(proj, "status"),
        "created_at": proj.get("createdAt"),
        "updated_at": proj.get("updatedAt"),
    }
