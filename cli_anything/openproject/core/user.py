"""User and machine management for OpenProject.

Machines are modeled as users with login prefix 'machine.'.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from typing import Any

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _parse_duration_to_hours,
    _link_href,
    _link_title,
    _extract_id_from_href,
)


def list_users(session: Session) -> list[dict]:
    """List all users."""
    users = session.api.list_users()
    return [_summarize_user(u) for u in users]


def get_user(session: Session, user_id: int) -> dict:
    """Get user details."""
    user = session.api.get_user(user_id)
    return _summarize_user(user)


def create_user(
    session: Session,
    login: str,
    first_name: str,
    last_name: str,
    email: str,
    password: str = "ChangeMe123!",
    admin: bool = False,
) -> dict:
    """Create a regular user."""
    user = session.api.create_user(
        login=login,
        first_name=first_name,
        last_name=last_name,
        email=email,
        password=password,
        admin=admin,
    )
    return _summarize_user(user)


def create_machine(
    session: Session,
    name: str,
    email: str | None = None,
) -> dict:
    """Create a machine user with 'machine.' prefix.

    Args:
        name: Machine name (e.g., 'cnc-1' becomes login 'machine.cnc-1').
        email: Optional email. Auto-generated if not provided.
    """
    login = f"machine.{name}" if not name.startswith("machine.") else name
    clean_name = login.replace("machine.", "")
    parts = clean_name.replace("-", " ").replace("_", " ").title().split()
    first_name = parts[0] if parts else "Machine"
    last_name = " ".join(parts[1:]) if len(parts) > 1 else clean_name.upper()

    if email is None:
        email = f"{login.replace('.', '-')}@machines.local"

    return create_user(
        session=session,
        login=login,
        first_name=first_name,
        last_name=last_name,
        email=email,
        password="MachineUser123!",
        admin=False,
    )


def delete_user(session: Session, user_id: int) -> dict:
    """Delete a user. Falls back to locking if delete is not permitted."""
    from cli_anything.openproject.utils.openproject_backend import OpenProjectError
    try:
        session.api.delete_user(user_id)
        return {"deleted": True, "locked": False, "user_id": user_id}
    except OpenProjectError:
        # API key auth often lacks delete permission; lock instead
        session.api.lock_user(user_id)
        return {"deleted": False, "locked": True, "user_id": user_id}


def list_machines(session: Session) -> list[dict]:
    """List only machine users (login starts with 'machine.')."""
    all_users = list_users(session)
    return [u for u in all_users if u.get("login", "").startswith("machine.")]


def get_user_workload(
    session: Session,
    project_ref: str | None = None,
) -> list[dict]:
    """Calculate workload per user based on assigned work packages.

    Returns list of dicts with user info and total assigned hours.
    """
    project_id = None
    if project_ref:
        project_id = session.api.resolve_project_id(project_ref)

    wps = session.api.list_work_packages(project_id=project_id)
    workload: dict[int, dict] = {}

    for wp in wps:
        assignee_href = _link_href(wp, "assignee")
        if not assignee_href:
            continue
        uid = _extract_id_from_href(assignee_href)
        if uid is None:
            continue

        hours = _parse_duration_to_hours(wp.get("estimatedTime"))
        remaining = _parse_duration_to_hours(wp.get("remainingTime"))

        if uid not in workload:
            workload[uid] = {
                "user_id": uid,
                "user_name": _link_title(wp, "assignee") or f"User {uid}",
                "total_estimated_hours": 0.0,
                "total_remaining_hours": 0.0,
                "task_count": 0,
                "tasks": [],
            }

        workload[uid]["total_estimated_hours"] += hours
        workload[uid]["total_remaining_hours"] += remaining
        workload[uid]["task_count"] += 1
        workload[uid]["tasks"].append({
            "wp_id": wp.get("id"),
            "subject": wp.get("subject"),
            "estimated_hours": hours,
            "remaining_hours": remaining,
            "status": _link_title(wp, "status"),
        })

    return sorted(workload.values(), key=lambda x: x["total_estimated_hours"], reverse=True)


def _summarize_user(user: dict) -> dict:
    """Extract key fields from a HAL+JSON user."""
    login = user.get("login", "")
    return {
        "id": user.get("id"),
        "login": login,
        "name": user.get("name"),
        "first_name": user.get("firstName"),
        "last_name": user.get("lastName"),
        "email": user.get("email"),
        "admin": user.get("admin"),
        "status": user.get("status"),
        "is_machine": login.startswith("machine."),
        "created_at": user.get("createdAt"),
    }
