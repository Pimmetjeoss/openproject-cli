"""Notification management for OpenProject.

Notifications alert users about changes to watched resources.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _extract_id_from_href,
    _link_href,
    _link_title,
)


def list_notifications(session: Session) -> list[dict]:
    """List all notifications for the current user."""
    notifications = session.api.list_notifications()
    return [_summarize_notification(n) for n in notifications]


def mark_read(session: Session, notification_id: int) -> dict:
    """Mark a single notification as read."""
    session.api.mark_notification_read(notification_id)
    return {"marked_read": True, "notification_id": notification_id}


def mark_all_read(session: Session) -> dict:
    """Mark all notifications as read."""
    session.api.mark_all_notifications_read()
    return {"marked_all_read": True}


def _summarize_notification(notif: dict) -> dict:
    """Extract key fields from a HAL+JSON notification resource."""
    links = notif.get("_links", {})

    resource_link = links.get("resource", {})
    resource_type = resource_link.get("_type") or resource_link.get("title")
    resource_href = resource_link.get("href") if isinstance(resource_link, dict) else None
    resource_id = _extract_id_from_href(resource_href)

    return {
        "id": notif.get("id"),
        "reason": notif.get("reason"),
        "read_ian": notif.get("readIAN", False),
        "created_at": notif.get("createdAt"),
        "updated_at": notif.get("updatedAt"),
        "resource_type": resource_type,
        "resource_id": resource_id,
        "project_name": _link_title(notif, "project"),
        "actor_name": _link_title(notif, "actor"),
    }
