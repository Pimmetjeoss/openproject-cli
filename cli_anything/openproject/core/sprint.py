"""Sprint planning for OpenProject.

Sprint-level analytics: burndown, velocity, and sprint summaries.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.core.version import _summarize_version
from cli_anything.openproject.core.workpackage import _summarize_wp
from cli_anything.openproject.utils.openproject_backend import (
    OpenProjectError,
    _parse_duration_to_hours,
)


# ---------------------------------------------------------------------------
# Closed status names (WPs considered "done")
# ---------------------------------------------------------------------------

_CLOSED_STATUSES = {"closed", "rejected"}


def _is_closed_status(status_name: str | None) -> bool:
    """Check if a status name represents a closed/done state."""
    if not status_name:
        return False
    return status_name.lower() in _CLOSED_STATUSES


# ---------------------------------------------------------------------------
# Sprint summary
# ---------------------------------------------------------------------------

def sprint_summary(session: Session, version_id: int) -> dict:
    """Get a sprint summary with all its WPs, total/completed story points, progress.

    Args:
        session: Active session.
        version_id: The version (sprint) ID.

    Returns:
        Dict with version details, SP counts, task counts, and WP list.
    """
    version_raw = session.api.get_version(version_id)
    version_info = _summarize_version(version_raw)

    filters = [{"version": {"operator": "=", "values": [str(version_id)]}}]
    raw_wps = session.api.list_work_packages(filters=filters)
    wps = [_summarize_wp(wp) for wp in raw_wps]

    total_sp = 0
    completed_sp = 0
    total_tasks = len(wps)
    completed_tasks = 0
    total_estimated_hours = 0.0

    for wp_summary, wp_raw in zip(wps, raw_wps):
        sp = wp_raw.get("storyPoints") or 0
        total_sp += sp
        if _is_closed_status(wp_summary.get("status")):
            completed_sp += sp
            completed_tasks += 1
        total_estimated_hours += wp_summary.get("estimated_hours") or 0.0

    return {
        "version": version_info,
        "total_story_points": total_sp,
        "completed_story_points": completed_sp,
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "total_estimated_hours": total_estimated_hours,
        "work_packages": wps,
    }


# ---------------------------------------------------------------------------
# Sprint burndown
# ---------------------------------------------------------------------------

def sprint_burndown(session: Session, version_id: int) -> dict:
    """Calculate sprint burndown chart data.

    Uses a simplified model: ideal burndown (linear from total to 0)
    and current remaining (total - completed).

    Args:
        session: Active session.
        version_id: The version (sprint) ID.

    Returns:
        Dict with sprint name, total SP, and burndown data points.
    """
    version_raw = session.api.get_version(version_id)
    version_info = _summarize_version(version_raw)

    filters = [{"version": {"operator": "=", "values": [str(version_id)]}}]
    raw_wps = session.api.list_work_packages(filters=filters)
    wps = [_summarize_wp(wp) for wp in raw_wps]

    total_sp = 0
    completed_sp = 0
    for wp_summary, wp_raw in zip(wps, raw_wps):
        sp = wp_raw.get("storyPoints") or 0
        total_sp += sp
        if _is_closed_status(wp_summary.get("status")):
            completed_sp += sp

    remaining_sp = total_sp - completed_sp

    # Determine sprint date range
    start_date = version_info.get("start_date")
    end_date = version_info.get("end_date")

    if not start_date or not end_date:
        # Fall back to WP date range
        wp_starts = [
            wp.get("start_date") for wp in wps if wp.get("start_date")
        ]
        wp_ends = [
            wp.get("due_date") for wp in wps if wp.get("due_date")
        ]
        if wp_starts:
            start_date = min(wp_starts)
        if wp_ends:
            end_date = max(wp_ends)

    burndown: list[dict] = []
    if start_date and end_date:
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        end_dt = datetime.strptime(end_date, "%Y-%m-%d")
        total_days = max((end_dt - start_dt).days, 1)

        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

        for day_offset in range(total_days + 1):
            current_dt = start_dt + timedelta(days=day_offset)
            date_str = current_dt.strftime("%Y-%m-%d")

            # Ideal burndown: linear from total_sp to 0
            ideal = total_sp * (1 - day_offset / total_days)

            # Actual: if day is in the past or today, use current remaining
            # If day is in the future, mark as None (unknown)
            if current_dt <= today:
                actual = remaining_sp
            else:
                actual = None

            burndown.append({
                "date": date_str,
                "ideal_sp": round(ideal, 1),
                "remaining_sp": actual,
            })

    return {
        "sprint_name": version_info.get("name", ""),
        "total_sp": total_sp,
        "completed_sp": completed_sp,
        "remaining_sp": remaining_sp,
        "start_date": start_date,
        "end_date": end_date,
        "burndown": burndown,
    }


# ---------------------------------------------------------------------------
# Velocity
# ---------------------------------------------------------------------------

def velocity(session: Session, project_ref: str) -> list[dict]:
    """Calculate velocity across sprints for a project.

    Args:
        session: Active session.
        project_ref: Project ID or identifier.

    Returns:
        Sorted list of sprint velocity data.
    """
    project_id = session.api.resolve_project_id(project_ref)
    versions_raw = session.api.list_versions(project_id=project_id)

    results: list[dict] = []
    for v_raw in versions_raw:
        v = _summarize_version(v_raw)
        vid = v["id"]

        filters = [{"version": {"operator": "=", "values": [str(vid)]}}]
        raw_wps = session.api.list_work_packages(filters=filters)
        wps = [_summarize_wp(wp) for wp in raw_wps]

        total_sp = 0
        completed_sp = 0
        for wp_summary, wp_raw in zip(wps, raw_wps):
            sp = wp_raw.get("storyPoints") or 0
            total_sp += sp
            if _is_closed_status(wp_summary.get("status")):
                completed_sp += sp

        completion_pct = round(completed_sp / total_sp * 100, 1) if total_sp > 0 else 0.0

        results.append({
            "sprint": v["name"],
            "version_id": vid,
            "status": v["status"],
            "completed_sp": completed_sp,
            "total_sp": total_sp,
            "completion_pct": completion_pct,
        })

    # Sort: closed sprints first (by name), then open sprints
    results.sort(key=lambda r: (0 if r["status"] == "closed" else 1, r["sprint"]))
    return results


# ---------------------------------------------------------------------------
# Sprint board
# ---------------------------------------------------------------------------

def sprint_board(session: Session, version_id: int) -> dict:
    """Show WPs grouped by status for a sprint (Kanban view).

    Args:
        session: Active session.
        version_id: The version (sprint) ID.

    Returns:
        Dict with sprint name and columns (status -> list of WP summaries).
    """
    version_raw = session.api.get_version(version_id)
    version_info = _summarize_version(version_raw)

    filters = [{"version": {"operator": "=", "values": [str(version_id)]}}]
    raw_wps = session.api.list_work_packages(filters=filters)

    columns: dict[str, list[dict]] = defaultdict(list)
    for wp_raw in raw_wps:
        wp_summary = _summarize_wp(wp_raw)
        # Also attach story points from raw data
        wp_summary = {
            **wp_summary,
            "story_points": wp_raw.get("storyPoints"),
        }
        status_name = wp_summary.get("status") or "Unknown"
        columns[status_name].append(wp_summary)

    return {
        "sprint": version_info.get("name", ""),
        "version_id": version_id,
        "columns": dict(columns),
    }
