"""Project membership management for OpenProject.

Memberships link users to projects with specific roles.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _extract_id_from_href,
    _link_href,
    _link_title,
)


def list_memberships(
    session: Session,
    project_ref: str | None = None,
) -> list[dict]:
    """List memberships, optionally filtered by project."""
    project_id = None
    if project_ref:
        project_id = session.api.resolve_project_id(project_ref)
    members = session.api.list_memberships(project_id=project_id)
    return [_summarize_membership(m) for m in members]


def add_membership(
    session: Session,
    project_ref: str,
    user_id: int,
    role: str = "Member",
) -> dict:
    """Add a user to a project with a given role."""
    project_id = session.api.resolve_project_id(project_ref)
    role_id = _resolve_role_id(session, role)
    mem = session.api.create_membership(
        project_id=project_id,
        user_id=user_id,
        role_ids=[role_id],
    )
    return _summarize_membership(mem)


def delete_membership(session: Session, membership_id: int) -> dict:
    """Delete a membership."""
    session.api.delete_membership(membership_id)
    return {"deleted": True, "membership_id": membership_id}


def update_membership(
    session: Session,
    membership_id: int,
    role: str = "Member",
) -> dict:
    """Update a membership's role."""
    role_id = _resolve_role_id(session, role)
    mem = session.api.update_membership(
        membership_id,
        _links={"roles": [{"href": f"/api/v3/roles/{role_id}"}]},
    )
    return _summarize_membership(mem)


def _resolve_role_id(session: Session, name_or_id: str) -> int:
    """Resolve role name or ID to numeric ID."""
    if name_or_id.isdigit():
        return int(name_or_id)
    for r in session.get_roles():
        if r["name"].lower() == name_or_id.lower():
            return r["id"]
    raise ValueError(
        f"Unknown role '{name_or_id}'. Available: "
        + ", ".join(r["name"] for r in session.get_roles())
    )


def _summarize_membership(mem: dict) -> dict:
    """Extract key fields from a HAL+JSON membership."""
    embedded = mem.get("_embedded", {})

    principal = embedded.get("principal", {})
    project = embedded.get("project", {})
    roles = embedded.get("roles", [])

    return {
        "id": mem.get("id"),
        "user_id": principal.get("id"),
        "user_name": principal.get("name"),
        "user_login": principal.get("login"),
        "project_id": project.get("id"),
        "project_name": project.get("name"),
        "roles": [{"id": r.get("id"), "name": r.get("name")} for r in roles],
        "created_at": mem.get("createdAt"),
    }
