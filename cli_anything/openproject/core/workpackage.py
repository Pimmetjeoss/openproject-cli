"""Work package CRUD, assignment, and hierarchy for OpenProject.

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


def list_work_packages(
    session: Session,
    project_ref: str | None = None,
    status: str | None = None,
    assignee: str | None = None,
    wp_type: str | None = None,
) -> list[dict]:
    """List work packages with optional filters."""
    project_id = None
    if project_ref:
        project_id = session.api.resolve_project_id(project_ref)

    filters = []
    if status:
        status_id = session.resolve_status_id(status)
        filters.append({"status": {"operator": "=", "values": [str(status_id)]}})
    if assignee:
        filters.append(
            {"assignee": {"operator": "=", "values": [assignee]}}
        )
    if wp_type:
        type_id = session.resolve_type_id(wp_type)
        filters.append({"type": {"operator": "=", "values": [str(type_id)]}})

    wps = session.api.list_work_packages(
        project_id=project_id,
        filters=filters if filters else None,
    )
    return [_summarize_wp(wp) for wp in wps]


def search_work_packages(
    session: Session,
    text: str,
    project_ref: str | None = None,
) -> list[dict]:
    """Search work packages by subject text."""
    project_id = None
    if project_ref:
        project_id = session.api.resolve_project_id(project_ref)
    filters = [{"subjectOrId": {"operator": "**", "values": [text]}}]
    wps = session.api.list_work_packages(project_id=project_id, filters=filters)
    return [_summarize_wp(wp) for wp in wps]


def get_work_package(session: Session, wp_id: int) -> dict:
    """Get full work package details."""
    wp = session.api.get_work_package(wp_id)
    summary = _summarize_wp(wp)
    # Add relations
    relations = session.api.list_wp_relations(wp_id)
    summary["relations"] = [_summarize_relation(r) for r in relations]
    return summary


def create_work_package(
    session: Session,
    project_ref: str,
    subject: str,
    wp_type: str = "Task",
    assignee_id: int | None = None,
    estimated_hours: float | None = None,
    start_date: str | None = None,
    due_date: str | None = None,
    parent_id: int | None = None,
    schedule_manually: bool = False,
    priority: str | None = None,
    description: str = "",
    status: str | None = None,
    percentage_done: int | None = None,
    version_id: int | None = None,
    responsible_id: int | None = None,
    story_points: int | None = None,
) -> dict:
    """Create a work package."""
    project_id = session.api.resolve_project_id(project_ref)
    type_id = session.resolve_type_id(wp_type)
    priority_id = None
    if priority:
        priority_id = session.resolve_priority_id(priority)
    status_id = 1
    if status:
        status_id = session.resolve_status_id(status)
    est_time = None
    if estimated_hours is not None:
        est_time = _hours_to_duration(estimated_hours)

    wp = session.api.create_work_package(
        project_id=project_id,
        subject=subject,
        type_id=type_id,
        status_id=status_id,
        assignee_id=assignee_id,
        estimated_time=est_time,
        start_date=start_date,
        due_date=due_date,
        parent_id=parent_id,
        schedule_manually=schedule_manually,
        priority_id=priority_id,
        description=description,
        percentage_done=percentage_done,
        version_id=version_id,
        responsible_id=responsible_id,
        story_points=story_points,
    )
    return _summarize_wp(wp)


def update_work_package(
    session: Session,
    wp_id: int,
    subject: str | None = None,
    status: str | None = None,
    assignee_id: int | None = None,
    estimated_hours: float | None = None,
    remaining_hours: float | None = None,
    start_date: str | None = None,
    due_date: str | None = None,
    percentage_done: int | None = None,
    schedule_manually: bool | None = None,
    priority: str | None = None,
    description: str | None = None,
    parent_id: int | None = None,
    version_id: int | None = None,
    responsible_id: int | None = None,
    story_points: int | None = None,
) -> dict:
    """Update a work package. Only provided fields are changed."""
    fields: dict[str, Any] = {}
    links: dict[str, Any] = {}

    if subject is not None:
        fields["subject"] = subject
    if description is not None:
        fields["description"] = {"raw": description}
    if start_date is not None:
        fields["startDate"] = start_date
    if due_date is not None:
        fields["dueDate"] = due_date
    if percentage_done is not None:
        fields["percentageDone"] = percentage_done
    if schedule_manually is not None:
        fields["scheduleManually"] = schedule_manually
    if estimated_hours is not None:
        fields["estimatedTime"] = _hours_to_duration(estimated_hours)
    if remaining_hours is not None:
        fields["remainingTime"] = _hours_to_duration(remaining_hours)
    if story_points is not None:
        fields["storyPoints"] = story_points

    if status is not None:
        status_id = session.resolve_status_id(status)
        links["status"] = {"href": f"/api/v3/statuses/{status_id}"}
    if priority is not None:
        priority_id = session.resolve_priority_id(priority)
        links["priority"] = {"href": f"/api/v3/priorities/{priority_id}"}
    if assignee_id is not None:
        if assignee_id == 0:
            links["assignee"] = {"href": None}
        else:
            links["assignee"] = {"href": f"/api/v3/users/{assignee_id}"}
    if parent_id is not None:
        if parent_id == 0:
            links["parent"] = {"href": None}
        else:
            links["parent"] = {"href": f"/api/v3/work_packages/{parent_id}"}
    if version_id is not None:
        if version_id == 0:
            links["version"] = {"href": None}
        else:
            links["version"] = {"href": f"/api/v3/versions/{version_id}"}
    if responsible_id is not None:
        if responsible_id == 0:
            links["responsible"] = {"href": None}
        else:
            links["responsible"] = {"href": f"/api/v3/users/{responsible_id}"}

    if links:
        fields["_links"] = links

    wp = session.api.update_work_package(wp_id, **fields)
    return _summarize_wp(wp)


def delete_work_package(session: Session, wp_id: int) -> dict:
    """Delete a work package."""
    session.api.delete_work_package(wp_id)
    return {"deleted": True, "wp_id": wp_id}


def assign_work_package(session: Session, wp_id: int, user_id: int) -> dict:
    """Assign a user to a work package."""
    return update_work_package(session, wp_id, assignee_id=user_id)


def build_tree(session: Session, project_ref: str | None = None) -> list[dict]:
    """Build hierarchical tree of work packages."""
    wps = list_work_packages(session, project_ref=project_ref)

    by_id = {wp["id"]: {**wp, "children": []} for wp in wps}
    roots: list[dict] = []

    for wp in wps:
        parent = wp.get("parent_id")
        if parent and parent in by_id:
            by_id[parent]["children"].append(by_id[wp["id"]])
        else:
            roots.append(by_id[wp["id"]])

    return roots


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _summarize_wp(wp: dict) -> dict:
    """Extract key fields from a HAL+JSON work package."""
    return {
        "id": wp.get("id"),
        "subject": wp.get("subject"),
        "type": _link_title(wp, "type"),
        "status": _link_title(wp, "status"),
        "priority": _link_title(wp, "priority"),
        "assignee": _link_title(wp, "assignee"),
        "assignee_id": _extract_id_from_href(_link_href(wp, "assignee")),
        "project": _link_title(wp, "project"),
        "project_id": _extract_id_from_href(_link_href(wp, "project")),
        "parent_id": _extract_id_from_href(_link_href(wp, "parent")),
        "start_date": wp.get("startDate"),
        "due_date": wp.get("dueDate"),
        "duration": wp.get("duration"),
        "estimated_time": wp.get("estimatedTime"),
        "estimated_hours": _parse_duration_to_hours(wp.get("estimatedTime")),
        "remaining_time": wp.get("remainingTime"),
        "remaining_hours": _parse_duration_to_hours(wp.get("remainingTime")),
        "percentage_done": wp.get("percentageDone"),
        "story_points": wp.get("storyPoints"),
        "version": _link_title(wp, "version"),
        "version_id": _extract_id_from_href(_link_href(wp, "version")),
        "responsible": _link_title(wp, "responsible"),
        "responsible_id": _extract_id_from_href(_link_href(wp, "responsible")),
        "schedule_manually": wp.get("scheduleManually"),
        "derived_start_date": wp.get("derivedStartDate"),
        "derived_due_date": wp.get("derivedDueDate"),
        "derived_estimated_hours": _parse_duration_to_hours(wp.get("derivedEstimatedTime")),
        "ignore_non_working_days": wp.get("ignoreNonWorkingDays"),
        "created_at": wp.get("createdAt"),
        "updated_at": wp.get("updatedAt"),
    }


def _summarize_relation(rel: dict) -> dict:
    """Summarize a relation."""
    return {
        "id": rel.get("id"),
        "type": rel.get("type"),
        "reverse_type": rel.get("reverseType"),
        "lag": rel.get("lag", 0),
        "from_id": _extract_id_from_href(_link_href(rel, "from")),
        "from_title": _link_title(rel, "from"),
        "to_id": _extract_id_from_href(_link_href(rel, "to")),
        "to_title": _link_title(rel, "to"),
    }
