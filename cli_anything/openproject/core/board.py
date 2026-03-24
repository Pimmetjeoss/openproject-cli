"""Board (Kanban) management for OpenProject.

Boards are grid-based views for organizing work packages visually.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _extract_id_from_href,
    _link_href,
    _link_title,
)


def list_boards(
    session: Session,
    project_ref: str | None = None,
) -> list[dict]:
    """List boards, optionally filtered by project.

    Boards are grids whose scope href contains '/boards'.
    """
    resp = session.api.get("grids")
    grids = resp.get("_embedded", {}).get("elements", [])

    boards = [
        g for g in grids
        if _is_board(g)
    ]

    if project_ref:
        project_id = session.api.resolve_project_id(project_ref)
        boards = [
            b for b in boards
            if _project_id_from_scope(_link_href(b, "scope")) == project_id
        ]

    return [_summarize_board(b) for b in boards]


def get_board(session: Session, board_id: int) -> dict:
    """Get detailed board information with widgets."""
    grid = session.api.get(f"grids/{board_id}")
    return _summarize_board(grid)


def _is_board(grid: dict) -> bool:
    """Check whether a grid is a board by inspecting scope href."""
    scope_href = _link_href(grid, "scope") or ""
    return "/boards" in scope_href


def _project_id_from_scope(scope_href: str | None) -> int | None:
    """Extract project ID from a board scope href.

    Scope hrefs look like '/projects/123/boards' or similar.
    """
    if not scope_href:
        return None
    import re
    match = re.search(r"/projects/(\d+)/", scope_href)
    if match:
        return int(match.group(1))
    return _extract_id_from_href(scope_href)


def _extract_project_identifier_from_scope(scope_href: str | None) -> str | None:
    """Extract project identifier segment from a scope href."""
    if not scope_href:
        return None
    import re
    match = re.search(r"/projects/([^/]+)/", scope_href)
    return match.group(1) if match else None


def _summarize_board(grid: dict) -> dict:
    """Extract key fields from a HAL+JSON grid (board)."""
    scope_href = _link_href(grid, "scope")
    project_identifier = _extract_project_identifier_from_scope(scope_href)

    widgets = []
    for w in grid.get("widgets", []):
        options = w.get("options", {})
        widgets.append({
            "id": w.get("id"),
            "identifier": w.get("identifier", ""),
            "title": options.get("title", options.get("name", "")),
        })

    return {
        "id": grid.get("id"),
        "row_count": grid.get("rowCount"),
        "column_count": grid.get("columnCount"),
        "scope": scope_href,
        "project": project_identifier,
        "widgets": widgets,
    }
