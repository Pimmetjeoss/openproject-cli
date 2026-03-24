"""Document management for OpenProject.

Documents organize project-related files and references.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _extract_id_from_href,
    _link_href,
    _link_title,
)


def list_documents(
    session: Session,
    project_ref: str | None = None,
) -> list[dict]:
    """List documents, optionally filtered by project."""
    project_id = None
    if project_ref:
        project_id = session.api.resolve_project_id(project_ref)
    documents = session.api.list_documents(project_id=project_id)
    return [_summarize_document(d) for d in documents]


def get_document(session: Session, document_id: int) -> dict:
    """Get document details."""
    d = session.api.get_document(document_id)
    return _summarize_document(d)


def _summarize_document(d: dict) -> dict:
    """Extract key fields from a HAL+JSON document."""
    desc_raw = ""
    desc = d.get("description")
    if isinstance(desc, dict):
        desc_raw = desc.get("raw", "")
    elif isinstance(desc, str):
        desc_raw = desc

    return {
        "id": d.get("id"),
        "title": d.get("title"),
        "description": desc_raw,
        "project_id": _extract_id_from_href(_link_href(d, "project")),
        "project_name": _link_title(d, "project"),
        "created_at": d.get("createdAt"),
    }
