"""Advanced planning analysis for OpenProject.

Dependency analysis, progress tracking, capacity planning, and timeline views.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

import datetime
from collections import defaultdict
from typing import Any

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.core.workpackage import list_work_packages
from cli_anything.openproject.core.relation import list_relations
from cli_anything.openproject.utils.openproject_backend import OpenProjectError


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

HOURS_PER_DAY = 8
DAYS_PER_WEEK = 5
HOURS_PER_WEEK = HOURS_PER_DAY * DAYS_PER_WEEK  # 40
AT_RISK_DAYS = 7
AT_RISK_PCT_THRESHOLD = 50

# Closed-status names (case-insensitive match)
_CLOSED_STATUSES = {"closed", "rejected"}

# Types considered milestones, phases, or epics for timeline view
_MILESTONE_TYPES = {"milestone"}
_PHASE_TYPES = {"phase", "summary task"}
_EPIC_TYPES = {"epic"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_closed(status: str | None) -> bool:
    """Check if a status name represents a closed state."""
    if not status:
        return False
    return status.strip().lower() in _CLOSED_STATUSES


def _count_work_days(start: datetime.date, end: datetime.date) -> int:
    """Count weekday (Mon-Fri) days in the range [start, end] inclusive."""
    if end < start:
        return 0
    count = 0
    current = start
    while current <= end:
        if current.weekday() < 5:  # Mon=0 .. Fri=4
            count += 1
        current += datetime.timedelta(days=1)
    return max(count, 1)


def _week_start(d: datetime.date) -> datetime.date:
    """Return Monday of the week containing *d*."""
    return d - datetime.timedelta(days=d.weekday())


# ---------------------------------------------------------------------------
# dependency_analysis
# ---------------------------------------------------------------------------

def dependency_analysis(
    session: Session,
    project_ref: str,
) -> dict:
    """Full dependency graph analysis for a project.

    Returns dict with blocked tasks, blocking chains, orphaned tasks,
    parallel path count, and cycle detection.
    """
    wps = list_work_packages(session, project_ref=project_ref)
    rels = list_relations(session)

    wp_by_id: dict[int, dict] = {wp["id"]: wp for wp in wps}
    wp_ids = set(wp_by_id.keys())

    # Build adjacency lists for finish-to-start dependencies
    # predecessor -> successor
    successors: dict[int, list[int]] = defaultdict(list)
    predecessors: dict[int, list[int]] = defaultdict(list)

    project_rels = []
    for rel in rels:
        pred: int | None = None
        succ: int | None = None

        if rel["type"] == "follows":
            # from follows to => to is predecessor, from is successor
            pred = rel["to_id"]
            succ = rel["from_id"]
        elif rel["type"] == "precedes":
            pred = rel["from_id"]
            succ = rel["to_id"]
        elif rel["type"] == "blocks":
            pred = rel["from_id"]
            succ = rel["to_id"]
        elif rel["type"] == "blocked":
            pred = rel["to_id"]
            succ = rel["from_id"]
        else:
            # 'relates' - still count as project relation but no direction
            if rel.get("from_id") in wp_ids or rel.get("to_id") in wp_ids:
                project_rels.append(rel)
            continue

        if pred in wp_ids and succ in wp_ids:
            successors[pred].append(succ)
            predecessors[succ].append(pred)
            project_rels.append(rel)
        elif pred in wp_ids or succ in wp_ids:
            project_rels.append(rel)

    # --- Blocked tasks (have unfinished predecessors) ---
    blocked_tasks = []
    for wp_id in wp_ids:
        preds = predecessors.get(wp_id, [])
        if not preds:
            continue
        unfinished = [
            {
                "id": pid,
                "subject": wp_by_id[pid]["subject"],
                "status": wp_by_id[pid].get("status", ""),
            }
            for pid in preds
            if pid in wp_by_id and not _is_closed(wp_by_id[pid].get("status"))
        ]
        if unfinished:
            blocked_tasks.append({
                "id": wp_id,
                "subject": wp_by_id[wp_id]["subject"],
                "blocked_by": unfinished,
            })

    # --- Blocking chains (longest paths) ---
    chains = _find_blocking_chains(wp_ids, successors, wp_by_id)

    # --- Orphaned tasks (no dependencies at all) ---
    has_dependency = set()
    for wp_id in wp_ids:
        if predecessors.get(wp_id) or successors.get(wp_id):
            has_dependency.add(wp_id)
    orphaned_tasks = [
        {"id": wp_id, "subject": wp_by_id[wp_id]["subject"]}
        for wp_id in sorted(wp_ids - has_dependency)
    ]

    # --- Parallel paths ---
    parallel_paths = _count_parallel_paths(wp_ids, successors, predecessors)

    # --- Cycle detection ---
    has_cycles = _detect_cycles(wp_ids, successors)

    return {
        "total_tasks": len(wps),
        "total_relations": len(project_rels),
        "blocked_tasks": blocked_tasks,
        "blocking_chains": chains,
        "orphaned_tasks": orphaned_tasks,
        "parallel_paths": parallel_paths,
        "has_cycles": has_cycles,
    }


def _find_blocking_chains(
    wp_ids: set[int],
    successors: dict[int, list[int]],
    wp_by_id: dict[int, dict],
) -> list[dict]:
    """Find all maximal blocking chains (longest paths from roots)."""
    # Find root nodes (no predecessors in this subgraph)
    has_pred = set()
    for succ_list in successors.values():
        for s in succ_list:
            has_pred.add(s)
    roots = [wid for wid in wp_ids if wid not in has_pred and wid in _nodes_in_graph(successors)]

    chains: list[list[int]] = []
    for root in roots:
        _dfs_chains(root, [root], successors, wp_ids, chains)

    if not chains:
        return []

    # Sort by length descending
    chains.sort(key=len, reverse=True)

    result = []
    for chain_ids in chains:
        chain_wps = [
            {"id": wid, "subject": wp_by_id[wid]["subject"]}
            for wid in chain_ids
            if wid in wp_by_id
        ]
        result.append({"chain": chain_wps, "length": len(chain_wps)})

    return result


def _nodes_in_graph(successors: dict[int, list[int]]) -> set[int]:
    """Return all node IDs that appear in the graph."""
    nodes = set(successors.keys())
    for succ_list in successors.values():
        nodes.update(succ_list)
    return nodes


def _dfs_chains(
    node: int,
    path: list[int],
    successors: dict[int, list[int]],
    wp_ids: set[int],
    chains: list[list[int]],
    visited: set[int] | None = None,
) -> None:
    """DFS to find all maximal paths."""
    if visited is None:
        visited = set()
    if node in visited:
        return
    visited = {*visited, node}

    succs = [s for s in successors.get(node, []) if s in wp_ids and s not in visited]
    if not succs:
        # Leaf — record chain if length > 1
        if len(path) > 1:
            chains.append(list(path))
        return

    for s in succs:
        _dfs_chains(s, [*path, s], successors, wp_ids, chains, visited)


def _count_parallel_paths(
    wp_ids: set[int],
    successors: dict[int, list[int]],
    predecessors: dict[int, list[int]],
) -> int:
    """Count independent connected components in the dependency graph."""
    graph_nodes = set()
    for wid in wp_ids:
        if predecessors.get(wid) or successors.get(wid):
            graph_nodes.add(wid)

    if not graph_nodes:
        return 0

    # BFS to find connected components (undirected)
    adj: dict[int, set[int]] = defaultdict(set)
    for node, succs in successors.items():
        for s in succs:
            if node in graph_nodes and s in graph_nodes:
                adj[node].add(s)
                adj[s].add(node)

    visited: set[int] = set()
    components = 0
    for node in graph_nodes:
        if node in visited:
            continue
        components += 1
        queue = [node]
        while queue:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)
            for neighbor in adj.get(current, set()):
                if neighbor not in visited:
                    queue.append(neighbor)

    return components


def _detect_cycles(
    wp_ids: set[int],
    successors: dict[int, list[int]],
) -> bool:
    """Detect cycles using DFS coloring."""
    WHITE, GRAY, BLACK = 0, 1, 2
    color: dict[int, int] = {wid: WHITE for wid in wp_ids}

    def dfs(node: int) -> bool:
        color[node] = GRAY
        for succ in successors.get(node, []):
            if succ not in wp_ids:
                continue
            if color[succ] == GRAY:
                return True
            if color[succ] == WHITE and dfs(succ):
                return True
        color[node] = BLACK
        return False

    for wid in wp_ids:
        if color[wid] == WHITE:
            if dfs(wid):
                return True
    return False


# ---------------------------------------------------------------------------
# progress_report
# ---------------------------------------------------------------------------

def progress_report(
    session: Session,
    project_ref: str,
) -> dict:
    """Project progress tracking — planned vs actual.

    Returns dict with task counts by status/type, completion stats,
    and timeline analysis (overdue, at-risk).
    """
    wps = list_work_packages(session, project_ref=project_ref)
    today = datetime.date.today()

    # --- By status ---
    by_status: dict[str, int] = defaultdict(int)
    for wp in wps:
        status_name = wp.get("status") or "Unknown"
        by_status[status_name] += 1

    # --- By type ---
    by_type: dict[str, int] = defaultdict(int)
    for wp in wps:
        type_name = wp.get("type") or "Unknown"
        by_type[type_name] += 1

    # --- Completion ---
    tasks_done = sum(1 for wp in wps if _is_closed(wp.get("status")))
    tasks_total = len(wps)

    hours_total = sum(wp.get("estimated_hours", 0) or 0 for wp in wps)
    hours_done = sum(
        (wp.get("estimated_hours", 0) or 0)
        for wp in wps
        if _is_closed(wp.get("status"))
    )

    pct = round(tasks_done / tasks_total * 100) if tasks_total > 0 else 0

    # --- Timeline analysis ---
    on_schedule = 0
    overdue = 0
    at_risk = 0
    overdue_tasks: list[dict] = []
    at_risk_tasks: list[dict] = []

    for wp in wps:
        due_str = wp.get("due_date")
        is_done = _is_closed(wp.get("status"))

        if not due_str:
            # No due date — count as on schedule
            on_schedule += 1
            continue

        due_date = datetime.date.fromisoformat(due_str)
        pct_done = wp.get("percentage_done", 0) or 0

        if is_done or due_date >= today:
            # Check at-risk: due within 7 days AND < 50% done AND not closed
            days_until = (due_date - today).days
            if (
                not is_done
                and 0 <= days_until <= AT_RISK_DAYS
                and pct_done < AT_RISK_PCT_THRESHOLD
            ):
                at_risk += 1
                at_risk_tasks.append({
                    "id": wp["id"],
                    "subject": wp["subject"],
                    "due_date": due_str,
                    "days_until_due": days_until,
                    "percentage_done": pct_done,
                })
            else:
                on_schedule += 1
        else:
            # Overdue: due date < today AND not closed
            overdue += 1
            overdue_tasks.append({
                "id": wp["id"],
                "subject": wp["subject"],
                "due_date": due_str,
                "status": wp.get("status", ""),
            })

    # Determine project name
    project_name = wps[0].get("project", project_ref) if wps else project_ref

    return {
        "project": project_name,
        "total_tasks": tasks_total,
        "by_status": dict(by_status),
        "by_type": dict(by_type),
        "completion": {
            "tasks_done": tasks_done,
            "tasks_total": tasks_total,
            "percentage": pct,
            "hours_done": hours_done,
            "hours_total": hours_total,
        },
        "timeline": {
            "on_schedule": on_schedule,
            "overdue": overdue,
            "at_risk": at_risk,
            "overdue_tasks": overdue_tasks,
            "at_risk_tasks": at_risk_tasks,
        },
    }


# ---------------------------------------------------------------------------
# capacity_report
# ---------------------------------------------------------------------------

def capacity_report(
    session: Session,
    project_ref: str,
    weeks: int = 4,
) -> dict:
    """Resource capacity planning over N weeks.

    Spreads estimated hours evenly across work days between start and due
    dates for each assigned work package.
    """
    wps = list_work_packages(session, project_ref=project_ref)
    today = datetime.date.today()
    period_start = _week_start(today)
    period_end = period_start + datetime.timedelta(weeks=weeks) - datetime.timedelta(days=1)

    # Build week boundaries
    week_starts: list[datetime.date] = []
    ws = period_start
    for _ in range(weeks):
        week_starts.append(ws)
        ws += datetime.timedelta(weeks=1)

    # Accumulate hours per user per week
    user_hours: dict[int, dict[str, Any]] = {}

    for wp in wps:
        assignee_id = wp.get("assignee_id")
        assignee_name = wp.get("assignee")
        if not assignee_id or not assignee_name:
            continue

        est_hours = wp.get("estimated_hours", 0) or 0
        if est_hours <= 0:
            continue

        start_str = wp.get("start_date")
        due_str = wp.get("due_date")
        if not start_str or not due_str:
            continue

        wp_start = datetime.date.fromisoformat(start_str)
        wp_due = datetime.date.fromisoformat(due_str)

        # Total work days in WP range
        total_work_days = _count_work_days(wp_start, wp_due)
        hours_per_day = est_hours / total_work_days

        # Initialize user if needed
        if assignee_id not in user_hours:
            user_hours[assignee_id] = {
                "user_id": assignee_id,
                "user_name": assignee_name,
                "week_hours": [0.0] * weeks,
            }

        # Spread hours across weeks in our reporting period
        for wi, ws_date in enumerate(week_starts):
            we_date = ws_date + datetime.timedelta(days=4)  # Friday

            # Overlap between WP range and this week
            overlap_start = max(wp_start, ws_date)
            overlap_end = min(wp_due, we_date)

            if overlap_start > overlap_end:
                continue

            overlap_days = _count_work_days(overlap_start, overlap_end)
            user_hours[assignee_id]["week_hours"][wi] += hours_per_day * overlap_days

    # Build result
    users_result: list[dict] = []
    total_assigned_all = 0.0
    total_available_all = 0.0
    overloaded: list[dict] = []

    for uid in sorted(user_hours.keys()):
        entry = user_hours[uid]
        week_data: list[dict] = []
        user_total_assigned = 0.0
        user_total_available = float(HOURS_PER_WEEK * weeks)

        for wi, ws_date in enumerate(week_starts):
            assigned = round(entry["week_hours"][wi], 1)
            utilization = round(assigned / HOURS_PER_WEEK * 100) if HOURS_PER_WEEK > 0 else 0
            week_data.append({
                "week_start": ws_date.isoformat(),
                "assigned_hours": assigned,
                "available_hours": HOURS_PER_WEEK,
                "utilization_pct": utilization,
            })
            user_total_assigned += assigned
            if utilization >= 100:
                overloaded.append({
                    "user_id": uid,
                    "user_name": entry["user_name"],
                    "week_start": ws_date.isoformat(),
                    "utilization_pct": utilization,
                })

        avg_util = round(user_total_assigned / user_total_available * 100) if user_total_available > 0 else 0

        users_result.append({
            "user_id": uid,
            "user_name": entry["user_name"],
            "weeks": week_data,
            "total_assigned": round(user_total_assigned, 1),
            "total_available": user_total_available,
            "avg_utilization": avg_util,
        })

        total_assigned_all += user_total_assigned
        total_available_all += user_total_available

    return {
        "hours_per_day": HOURS_PER_DAY,
        "hours_per_week": HOURS_PER_WEEK,
        "weeks": weeks,
        "start_date": period_start.isoformat(),
        "end_date": period_end.isoformat(),
        "users": users_result,
        "summary": {
            "total_assigned": round(total_assigned_all, 1),
            "total_available": total_available_all,
            "overloaded_users": overloaded,
        },
    }


# ---------------------------------------------------------------------------
# timeline_view
# ---------------------------------------------------------------------------

def timeline_view(
    session: Session,
    project_ref: str,
) -> dict:
    """Show milestones and summary tasks as a project timeline.

    Filters WPs to milestones, summary tasks / phases, and epics.
    Sorted by due date within each category.
    """
    wps = list_work_packages(session, project_ref=project_ref)
    all_wps_by_id = {wp["id"]: wp for wp in wps}

    milestones: list[dict] = []
    phases: list[dict] = []

    for wp in wps:
        wp_type = (wp.get("type") or "").lower()

        if wp_type in _MILESTONE_TYPES:
            milestones.append({
                "id": wp["id"],
                "subject": wp["subject"],
                "due_date": wp.get("due_date"),
                "status": wp.get("status", ""),
                "type": wp.get("type", ""),
            })
        elif wp_type in _PHASE_TYPES or wp_type in _EPIC_TYPES:
            # Count children
            children_count = sum(
                1 for other in wps if other.get("parent_id") == wp["id"]
            )
            phases.append({
                "id": wp["id"],
                "subject": wp["subject"],
                "start_date": wp.get("start_date"),
                "due_date": wp.get("due_date"),
                "status": wp.get("status", ""),
                "type": wp.get("type", ""),
                "children_count": children_count,
                "completion_pct": wp.get("percentage_done", 0) or 0,
            })

    # Sort by due date (None at the end)
    def _due_sort_key(item: dict) -> str:
        return item.get("due_date") or "9999-12-31"

    milestones.sort(key=_due_sort_key)
    phases.sort(key=_due_sort_key)

    return {
        "milestones": milestones,
        "phases": phases,
    }
