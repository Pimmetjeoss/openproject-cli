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


def copy_project(
    session: Session,
    source_ref: str,
    new_name: str,
    new_identifier: str | None = None,
) -> dict:
    """Copy a project including work packages and relations.

    Creates a new project, copies all WPs (preserving hierarchy), and
    re-creates relations between the copied WPs.

    Args:
        session: Active session.
        source_ref: Source project ID or identifier.
        new_name: Name for the new project.
        new_identifier: Optional identifier for the new project.

    Returns:
        Summary dict with source/new project info and copy counts.
    """
    from cli_anything.openproject.core import (
        workpackage as wp_mod,
        relation as rel_mod,
    )

    # 1. Get source project
    source = get_project(session, source_ref)

    # 2. Create new project
    new_proj = create_project(session, new_name, new_identifier)

    # 3. List WPs from source
    source_wps = wp_mod.list_work_packages(session, project_ref=source_ref)

    # 4. Create WPs in new project, mapping old_id -> new_id
    #    Sort: parents first (no parent_id), then children
    id_map: dict[int, int] = {}
    for wp in sorted(source_wps, key=lambda w: 0 if w.get("parent_id") is None else 1):
        parent_id = id_map.get(wp.get("parent_id")) if wp.get("parent_id") else None
        new_wp = wp_mod.create_work_package(
            session,
            str(new_proj["id"]),
            subject=wp["subject"],
            wp_type=wp.get("type", "Task"),
            estimated_hours=wp.get("estimated_hours") if wp.get("estimated_hours") else None,
            start_date=wp.get("start_date"),
            due_date=wp.get("due_date"),
            parent_id=parent_id,
            story_points=wp.get("story_points"),
            schedule_manually=True,
        )
        id_map[wp["id"]] = new_wp["id"]

    # 5. Copy relations
    source_rels = rel_mod.list_relations(session)
    copied_rels = 0
    for rel in source_rels:
        from_id = rel.get("from_id")
        to_id = rel.get("to_id")
        if from_id in id_map and to_id in id_map:
            try:
                rel_mod.add_relation(
                    session,
                    id_map[from_id],
                    id_map[to_id],
                    rel.get("type", "follows"),
                    rel.get("lag", 0),
                )
                copied_rels += 1
            except Exception:
                pass  # Skip relations that can't be created

    return {
        "source_project": source["name"],
        "new_project": new_proj,
        "copied_work_packages": len(id_map),
        "copied_relations": copied_rels,
    }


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
