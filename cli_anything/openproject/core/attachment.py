"""Attachment management for OpenProject work packages.

Supports upload, download, list, and delete of file attachments.
All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

from pathlib import Path

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    _extract_id_from_href,
    _link_href,
    _link_title,
)


def list_attachments(session: Session, wp_id: int) -> list[dict]:
    """List attachments on a work package."""
    resp = session.api.get(f"work_packages/{wp_id}/attachments")
    elements = resp.get("_embedded", {}).get("elements", [])
    return [_summarize_attachment(att) for att in elements]


def get_attachment(session: Session, attachment_id: int) -> dict:
    """Get attachment details."""
    att = session.api.get(f"attachments/{attachment_id}")
    return _summarize_attachment(att)


def upload_attachment(
    session: Session,
    wp_id: int,
    file_path: str,
    description: str = "",
) -> dict:
    """Upload a file as an attachment to a work package."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    result = session.api.upload_attachment(
        wp_id=wp_id,
        file_path=str(path),
        file_name=path.name,
        description=description,
    )
    return _summarize_attachment(result)


def download_attachment(
    session: Session,
    attachment_id: int,
    output_dir: str = ".",
) -> dict:
    """Download an attachment to a local directory."""
    att = session.api.get(f"attachments/{attachment_id}")
    summary = _summarize_attachment(att)
    file_name = summary["file_name"]
    download_url = summary["download_url"]
    output_path = Path(output_dir) / file_name
    session.api.download_file(download_url, str(output_path))
    return {
        "downloaded": True,
        "attachment_id": attachment_id,
        "file_name": file_name,
        "output_path": str(output_path),
    }


def delete_attachment(session: Session, attachment_id: int) -> dict:
    """Delete an attachment."""
    session.api.delete(f"attachments/{attachment_id}")
    return {"deleted": True, "attachment_id": attachment_id}


def _summarize_attachment(att: dict) -> dict:
    """Extract key fields from a HAL+JSON attachment."""
    desc_raw = ""
    desc = att.get("description")
    if isinstance(desc, dict):
        desc_raw = desc.get("raw", "")
    elif isinstance(desc, str):
        desc_raw = desc

    download_url = _link_href(att, "downloadLocation")
    if not download_url:
        download_url = _link_href(att, "staticDownloadLocation")

    return {
        "id": att.get("id"),
        "file_name": att.get("fileName"),
        "file_size": att.get("fileSize"),
        "content_type": att.get("contentType"),
        "description": desc_raw,
        "digest": att.get("digest"),
        "download_url": download_url,
        "author_name": _link_title(att, "author"),
        "created_at": att.get("createdAt"),
    }
