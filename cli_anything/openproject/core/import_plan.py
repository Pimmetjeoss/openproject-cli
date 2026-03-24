"""Import a project plan from a JSON file.

Supports batch creation of work packages and dependencies.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

import json
from pathlib import Path

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.core.workpackage import create_work_package
from cli_anything.openproject.core.relation import add_relation


def import_plan(
    session: Session,
    project_ref: str,
    plan_data: dict,
) -> dict:
    """Import a plan from a dict. Returns created WPs and relations.

    Args:
        session: Active session.
        project_ref: Project ID or identifier.
        plan_data: Dict with ``work_packages`` and optional ``relations``.

    Returns:
        Summary dict with counts, ref map, and created entities.
    """
    ref_to_id: dict[str, int] = {}
    created_wps: list[dict] = []

    wps = list(plan_data.get("work_packages", []))

    # Sort: parents first (those referenced as parent_ref by others)
    parent_refs = {
        wp.get("parent_ref")
        for wp in wps
        if wp.get("parent_ref")
    }
    sorted_wps = sorted(
        wps,
        key=lambda w: 0 if w.get("ref") in parent_refs else 1,
    )

    # Create each WP
    for wp_data in sorted_wps:
        ref = wp_data.get("ref", "")
        parent_id = None
        if wp_data.get("parent_ref") and wp_data["parent_ref"] in ref_to_id:
            parent_id = ref_to_id[wp_data["parent_ref"]]

        wp = create_work_package(
            session,
            project_ref,
            subject=wp_data["subject"],
            wp_type=wp_data.get("type", "Task"),
            estimated_hours=wp_data.get("estimated_hours"),
            start_date=wp_data.get("start_date"),
            due_date=wp_data.get("due_date"),
            assignee_id=wp_data.get("assignee_id"),
            parent_id=parent_id,
            story_points=wp_data.get("story_points"),
            version_id=wp_data.get("version_id"),
            schedule_manually=wp_data.get("schedule_manually", True),
        )
        ref_to_id[ref] = wp["id"]
        created_wps.append(wp)

    # Create relations
    created_rels: list[dict] = []
    for rel_data in plan_data.get("relations", []):
        from_id = ref_to_id.get(rel_data["from_ref"])
        to_id = ref_to_id.get(rel_data["to_ref"])
        if from_id and to_id:
            rel = add_relation(
                session,
                from_id,
                to_id,
                relation_type=rel_data.get("type", "follows"),
                lag=rel_data.get("lag", 0),
            )
            created_rels.append(rel)

    return {
        "created_work_packages": len(created_wps),
        "created_relations": len(created_rels),
        "ref_map": dict(ref_to_id),
        "work_packages": list(created_wps),
        "relations": list(created_rels),
    }


def import_plan_from_file(
    session: Session,
    project_ref: str,
    file_path: str,
) -> dict:
    """Import from a JSON file.

    Args:
        session: Active session.
        project_ref: Project ID or identifier.
        file_path: Path to JSON plan file.

    Returns:
        Summary dict (same as :func:`import_plan`).

    Raises:
        FileNotFoundError: If the plan file does not exist.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Plan file not found: {file_path}")
    plan_data = json.loads(path.read_text(encoding="utf-8"))
    return import_plan(session, project_ref, plan_data)
