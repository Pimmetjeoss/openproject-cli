"""Planning utilities: critical path, Gantt chart, workload analysis.

Uses work packages and relations from OpenProject to compute:
- Critical path (longest dependency chain)
- ASCII Gantt chart
- Resource workload overview
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.core.workpackage import list_work_packages
from cli_anything.openproject.core.relation import list_relations
from cli_anything.openproject.core.user import get_user_workload
from cli_anything.openproject.utils.openproject_backend import (
    _extract_id_from_href,
    _link_href,
    _link_title,
    _parse_duration_to_hours,
)


def compute_critical_path(
    session: Session,
    project_ref: str | None = None,
) -> dict:
    """Compute the critical path through a project's work packages.

    Uses finish-to-start dependencies (follows/precedes relations)
    to find the longest path through the network.

    Returns dict with:
        - critical_path: list of WP summaries on the critical path
        - total_duration_days: total working days
        - total_estimated_hours: sum of estimated hours on critical path
    """
    wps = list_work_packages(session, project_ref=project_ref)
    rels = list_relations(session)

    if not wps:
        return {"critical_path": [], "total_duration_days": 0, "total_estimated_hours": 0}

    wp_by_id = {wp["id"]: wp for wp in wps}
    wp_ids = set(wp_by_id.keys())

    # Build adjacency: predecessor -> list of successors (finish-to-start)
    successors: dict[int, list[int]] = defaultdict(list)
    predecessors: dict[int, list[int]] = defaultdict(list)

    for rel in rels:
        # "follows" means: from follows to, so 'to' must finish before 'from' starts
        # i.e., to -> from is the dependency direction
        if rel["type"] == "follows":
            pred = rel["to_id"]
            succ = rel["from_id"]
        elif rel["type"] == "precedes":
            pred = rel["from_id"]
            succ = rel["to_id"]
        else:
            continue

        if pred in wp_ids and succ in wp_ids:
            successors[pred].append(succ)
            predecessors[succ].append(pred)

    # Find start nodes (no predecessors)
    start_nodes = [wid for wid in wp_ids if wid not in predecessors]
    if not start_nodes:
        start_nodes = list(wp_ids)[:1]

    # Compute longest path using topological sort + dynamic programming
    # Distance = estimated hours or duration in days
    dist: dict[int, float] = {wid: 0.0 for wid in wp_ids}
    prev: dict[int, int | None] = {wid: None for wid in wp_ids}

    # Initialize start nodes with their own duration
    for wid in start_nodes:
        dist[wid] = _wp_duration_days(wp_by_id[wid])

    # Topological order via Kahn's algorithm
    in_degree = defaultdict(int)
    for wid in wp_ids:
        in_degree[wid] = len(predecessors.get(wid, []))

    queue = [wid for wid in wp_ids if in_degree[wid] == 0]
    topo_order: list[int] = []

    while queue:
        node = queue.pop(0)
        topo_order.append(node)
        for succ in successors.get(node, []):
            new_dist = dist[node] + _wp_duration_days(wp_by_id[succ])
            if new_dist > dist[succ]:
                dist[succ] = new_dist
                prev[succ] = node
            in_degree[succ] -= 1
            if in_degree[succ] == 0:
                queue.append(succ)

    # Find the end node with the maximum distance
    if not topo_order:
        return {"critical_path": [], "total_duration_days": 0, "total_estimated_hours": 0}

    end_node = max(topo_order, key=lambda wid: dist[wid])

    # Trace back the critical path
    path_ids: list[int] = []
    current = end_node
    while current is not None:
        path_ids.append(current)
        current = prev.get(current)
    path_ids.reverse()

    critical_wps = [wp_by_id[wid] for wid in path_ids if wid in wp_by_id]
    total_hours = sum(wp.get("estimated_hours", 0) for wp in critical_wps)

    return {
        "critical_path": critical_wps,
        "total_duration_days": dist[end_node],
        "total_estimated_hours": total_hours,
    }


def generate_gantt(
    session: Session,
    project_ref: str | None = None,
    width: int = 60,
) -> str:
    """Generate an ASCII Gantt chart for work packages.

    Args:
        session: Active session.
        project_ref: Optional project filter.
        width: Chart width in characters.

    Returns:
        ASCII Gantt chart as a string.
    """
    wps = list_work_packages(session, project_ref=project_ref)
    wps_with_dates = [
        wp for wp in wps if wp.get("start_date") and wp.get("due_date")
    ]

    if not wps_with_dates:
        return "No work packages with dates found."

    # Find date range
    all_starts = [datetime.strptime(wp["start_date"], "%Y-%m-%d") for wp in wps_with_dates]
    all_ends = [datetime.strptime(wp["due_date"], "%Y-%m-%d") for wp in wps_with_dates]
    min_date = min(all_starts)
    max_date = max(all_ends)
    total_days = max((max_date - min_date).days, 1)

    # Build chart
    lines: list[str] = []
    max_subject_len = max(len(wp["subject"][:30]) for wp in wps_with_dates)
    header_pad = max_subject_len + 2

    # Header with date markers
    header = " " * header_pad
    for i in range(0, width, max(width // 4, 1)):
        day_offset = int(i / width * total_days)
        date = min_date + timedelta(days=day_offset)
        label = date.strftime("%m/%d")
        pos = i
        if pos + len(label) <= width:
            header = header[:header_pad + pos] + label + header[header_pad + pos + len(label):]
    lines.append(header)
    lines.append(" " * header_pad + "=" * width)

    # Sort by start date
    wps_with_dates.sort(key=lambda wp: wp["start_date"])

    for wp in wps_with_dates:
        start = datetime.strptime(wp["start_date"], "%Y-%m-%d")
        end = datetime.strptime(wp["due_date"], "%Y-%m-%d")

        start_pos = int((start - min_date).days / total_days * width)
        end_pos = int((end - min_date).days / total_days * width)
        bar_len = max(end_pos - start_pos, 1)

        subject = wp["subject"][:max_subject_len].ljust(max_subject_len)
        bar = " " * start_pos + "█" * bar_len
        pct = wp.get("percentage_done", 0) or 0
        status_mark = f" {pct}%" if pct > 0 else ""

        assignee = wp.get("assignee") or ""
        suffix = f" [{assignee}]" if assignee else ""

        lines.append(f"{subject}  {bar}{status_mark}{suffix}")

    return "\n".join(lines)


def get_workload_overview(
    session: Session,
    project_ref: str | None = None,
) -> list[dict]:
    """Get resource workload overview."""
    return get_user_workload(session, project_ref=project_ref)


def enable_auto_scheduling(
    session: Session,
    project_ref: str | None = None,
) -> list[dict]:
    """Set scheduleManually=false on all work packages in a project.

    This triggers OpenProject's auto-scheduling engine.
    """
    wps = session.api.list_work_packages(
        project_id=(
            session.api.resolve_project_id(project_ref) if project_ref else None
        ),
    )
    results = []
    for wp in wps:
        if wp.get("scheduleManually", True):
            updated = session.api.update_work_package(
                wp["id"],
                scheduleManually=False,
            )
            results.append({
                "wp_id": updated.get("id"),
                "subject": updated.get("subject"),
                "schedule_manually": updated.get("scheduleManually"),
            })
    return results


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _wp_duration_days(wp: dict) -> float:
    """Get duration of a work package in days.

    Uses estimated_hours / 8 as fallback if no date range.
    """
    start = wp.get("start_date")
    due = wp.get("due_date")
    if start and due:
        s = datetime.strptime(start, "%Y-%m-%d")
        d = datetime.strptime(due, "%Y-%m-%d")
        return max((d - s).days, 1)
    hours = wp.get("estimated_hours", 0)
    if hours:
        return max(hours / 8, 1)
    return 1
