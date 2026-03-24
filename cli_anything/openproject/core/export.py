"""Export utilities for OpenProject data.

Exports project data as JSON or CSV.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.core.workpackage import list_work_packages
from cli_anything.openproject.core.project import get_project
from cli_anything.openproject.core.relation import list_relations
from cli_anything.openproject.core.user import get_user_workload


def export_json(
    session: Session,
    project_ref: str,
    output_path: str | None = None,
) -> dict:
    """Export full project data as JSON.

    Includes project info, work packages, relations, and workload.
    """
    project = get_project(session, project_ref)
    wps = list_work_packages(session, project_ref=project_ref)
    rels = list_relations(session)
    workload = get_user_workload(session, project_ref=project_ref)

    # Filter relations to this project's WPs
    wp_ids = {wp["id"] for wp in wps}
    project_rels = [
        r for r in rels
        if r.get("from_id") in wp_ids or r.get("to_id") in wp_ids
    ]

    data = {
        "project": project,
        "work_packages": wps,
        "relations": project_rels,
        "workload": workload,
        "export_info": {
            "total_work_packages": len(wps),
            "total_relations": len(project_rels),
            "total_workers": len(workload),
        },
    }

    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, default=str))
        return {
            "exported": True,
            "format": "json",
            "output": str(path),
            "file_size": path.stat().st_size,
        }

    return data


def export_csv(
    session: Session,
    project_ref: str,
    output_path: str | None = None,
) -> dict | str:
    """Export work packages as CSV.

    Returns CSV string if no output_path, or export info dict.
    """
    wps = list_work_packages(session, project_ref=project_ref)

    fieldnames = [
        "id", "subject", "type", "status", "priority",
        "assignee", "start_date", "due_date",
        "estimated_hours", "percentage_done",
        "parent_id", "schedule_manually",
    ]

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for wp in wps:
        writer.writerow(wp)

    csv_content = buf.getvalue()

    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(csv_content)
        return {
            "exported": True,
            "format": "csv",
            "output": str(path),
            "file_size": path.stat().st_size,
            "row_count": len(wps),
        }

    return csv_content
