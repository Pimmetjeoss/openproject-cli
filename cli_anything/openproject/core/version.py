"""Version (milestone/sprint) management for OpenProject.

Versions are containers for work packages — used for sprint planning,
milestone tracking, and release management.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from typing import Any

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _extract_id_from_href,
    _link_href,
    _link_title,
)


VALID_VERSION_STATUSES = {"open", "closed", "locked"}
VALID_SHARING = {"none", "descendants", "hierarchy", "tree", "system"}


def list_versions(
    session: Session,
    project_ref: str | None = None,
) -> list[dict]:
    """List versions, optionally filtered by project."""
    project_id = None
    if project_ref:
        project_id = session.api.resolve_project_id(project_ref)
    versions = session.api.list_versions(project_id=project_id)
    return [_summarize_version(v) for v in versions]


def get_version(session: Session, version_id: int) -> dict:
    """Get version details."""
    v = session.api.get_version(version_id)
    return _summarize_version(v)


def create_version(
    session: Session,
    project_ref: str,
    name: str,
    description: str = "",
    status: str = "open",
    start_date: str | None = None,
    end_date: str | None = None,
    sharing: str = "none",
) -> dict:
    """Create a version (sprint/milestone)."""
    if status not in VALID_VERSION_STATUSES:
        raise ValueError(
            f"Invalid status '{status}'. Must be one of: {', '.join(sorted(VALID_VERSION_STATUSES))}"
        )
    if sharing not in VALID_SHARING:
        raise ValueError(
            f"Invalid sharing '{sharing}'. Must be one of: {', '.join(sorted(VALID_SHARING))}"
        )
    project_id = session.api.resolve_project_id(project_ref)
    v = session.api.create_version(
        project_id=project_id,
        name=name,
        description=description,
        status=status,
        start_date=start_date,
        end_date=end_date,
        sharing=sharing,
    )
    return _summarize_version(v)


def update_version(
    session: Session,
    version_id: int,
    name: str | None = None,
    description: str | None = None,
    status: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    sharing: str | None = None,
) -> dict:
    """Update a version."""
    fields: dict[str, Any] = {}
    if name is not None:
        fields["name"] = name
    if description is not None:
        fields["description"] = {"raw": description}
    if status is not None:
        if status not in VALID_VERSION_STATUSES:
            raise ValueError(
                f"Invalid status '{status}'. Must be one of: {', '.join(sorted(VALID_VERSION_STATUSES))}"
            )
        fields["status"] = status
    if start_date is not None:
        fields["startDate"] = start_date
    if end_date is not None:
        fields["endDate"] = end_date
    if sharing is not None:
        fields["sharing"] = sharing
    v = session.api.update_version(version_id, **fields)
    return _summarize_version(v)


def delete_version(session: Session, version_id: int) -> dict:
    """Delete a version."""
    session.api.delete_version(version_id)
    return {"deleted": True, "version_id": version_id}


def _summarize_version(v: dict) -> dict:
    """Extract key fields from a HAL+JSON version."""
    desc_raw = ""
    desc = v.get("description")
    if isinstance(desc, dict):
        desc_raw = desc.get("raw", "")
    elif isinstance(desc, str):
        desc_raw = desc

    project_id = None
    project_name = None
    embedded = v.get("_embedded", {})
    def_proj = embedded.get("definingProject", {})
    if def_proj:
        project_id = def_proj.get("id")
        project_name = def_proj.get("name")
    if project_id is None:
        project_id = _extract_id_from_href(_link_href(v, "definingProject"))
        project_name = _link_title(v, "definingProject")

    return {
        "id": v.get("id"),
        "name": v.get("name"),
        "description": desc_raw,
        "status": v.get("status"),
        "start_date": v.get("startDate"),
        "end_date": v.get("endDate"),
        "sharing": v.get("sharing"),
        "project_id": project_id,
        "project_name": project_name,
        "created_at": v.get("createdAt"),
    }
