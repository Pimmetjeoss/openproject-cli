"""Relation (dependency) management for OpenProject.

Supports follows/precedes, blocks/blocked, relates.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _extract_id_from_href,
    _link_href,
    _link_title,
)


VALID_RELATION_TYPES = {"follows", "precedes", "blocks", "blocked", "relates"}


def list_relations(
    session: Session,
    wp_id: int | None = None,
) -> list[dict]:
    """List relations, optionally filtered by work package."""
    if wp_id:
        rels = session.api.list_wp_relations(wp_id)
    else:
        rels = session.api.list_relations()
    return [_summarize_relation(r) for r in rels]


def add_relation(
    session: Session,
    from_id: int,
    to_id: int,
    relation_type: str = "follows",
    lag: int = 0,
    description: str = "",
) -> dict:
    """Create a relation between two work packages.

    Args:
        from_id: Source work package ID.
        to_id: Target work package ID.
        relation_type: One of follows, precedes, blocks, blocked, relates.
        lag: Delay in days (only for follows/precedes).
        description: Optional description.
    """
    if relation_type not in VALID_RELATION_TYPES:
        raise ValueError(
            f"Invalid relation type '{relation_type}'. "
            f"Must be one of: {', '.join(sorted(VALID_RELATION_TYPES))}"
        )
    rel = session.api.create_relation(
        from_id=from_id,
        to_id=to_id,
        relation_type=relation_type,
        lag=lag,
        description=description,
    )
    return _summarize_relation(rel)


def delete_relation(session: Session, relation_id: int) -> dict:
    """Delete a relation."""
    session.api.delete_relation(relation_id)
    return {"deleted": True, "relation_id": relation_id}


def _summarize_relation(rel: dict) -> dict:
    """Extract key fields from a HAL+JSON relation."""
    return {
        "id": rel.get("id"),
        "type": rel.get("type"),
        "reverse_type": rel.get("reverseType"),
        "lag": rel.get("lag", 0),
        "description": rel.get("description"),
        "from_id": _extract_id_from_href(_link_href(rel, "from")),
        "from_title": _link_title(rel, "from"),
        "to_id": _extract_id_from_href(_link_href(rel, "to")),
        "to_title": _link_title(rel, "to"),
    }
