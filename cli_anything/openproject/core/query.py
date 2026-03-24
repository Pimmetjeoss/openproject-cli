"""Saved query management for OpenProject.

Queries store work package filters, column configs, and sort orders.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _extract_id_from_href,
    _link_href,
    _link_title,
)


def list_queries(
    session: Session,
    project_ref: str | None = None,
) -> list[dict]:
    """List saved queries, optionally filtered by project."""
    resp = session.api.get("queries")
    queries = resp.get("_embedded", {}).get("elements", [])
    if project_ref:
        project_id = session.api.resolve_project_id(project_ref)
        queries = [
            q for q in queries
            if _extract_id_from_href(_link_href(q, "project")) == project_id
        ]
    return [_summarize_query(q) for q in queries]


def get_query(session: Session, query_id: int) -> dict:
    """Get detailed query information including filters and columns."""
    q = session.api.get(f"queries/{query_id}")
    return _summarize_query(q)


def delete_query(session: Session, query_id: int) -> dict:
    """Delete a saved query."""
    session.api.delete(f"queries/{query_id}")
    return {"deleted": True, "query_id": query_id}


def _summarize_query(q: dict) -> dict:
    """Extract key fields from a HAL+JSON query."""
    filters = []
    for f in q.get("filters", []):
        f_links = f.get("_links", {})
        operator = f_links.get("operator", {})
        filters.append({
            "name": f.get("name", ""),
            "operator": operator.get("title", "") if isinstance(operator, dict) else "",
        })

    columns = []
    embedded = q.get("_embedded", {})
    embedded_columns = embedded.get("columns", [])
    if embedded_columns:
        columns = [c.get("name", "") for c in embedded_columns]
    else:
        link_columns = q.get("_links", {}).get("columns", [])
        if isinstance(link_columns, list):
            columns = [c.get("title", "") for c in link_columns]

    project_id = _extract_id_from_href(_link_href(q, "project"))
    project_name = _link_title(q, "project")

    return {
        "id": q.get("id"),
        "name": q.get("name"),
        "starred": q.get("starred", False),
        "filters": filters,
        "columns": columns,
        "project_id": project_id,
        "project_name": project_name,
        "created_at": q.get("createdAt"),
        "updated_at": q.get("updatedAt"),
    }
