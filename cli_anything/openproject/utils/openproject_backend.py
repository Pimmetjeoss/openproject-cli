"""OpenProject REST API v3 backend.

Wraps the HAL+JSON API at http://localhost:8090/api/v3/

Authentication:
    Basic auth with apikey:<token>

All responses are HAL+JSON; this module returns plain Python dicts.
All mutations return new data rather than modifying in place.
"""

from __future__ import annotations

import os
import re
from typing import Any
from urllib.parse import urljoin, quote

import requests
from requests.auth import HTTPBasicAuth
from requests.exceptions import ConnectionError, Timeout, RequestException


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_BASE_URL = os.environ.get(
    "OPENPROJECT_URL", "http://localhost:8090/api/v3/"
)
DEFAULT_API_KEY = os.environ.get(
    "OPENPROJECT_API_KEY",
    "",
)

_CANDIDATE_URLS = [
    "http://localhost:8090/api/v3/",
    "http://localhost:8080/api/v3/",
    "http://localhost:3000/api/v3/",
]


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class OpenProjectError(Exception):
    """Base exception for OpenProject API errors."""


class OpenProjectConnectionError(OpenProjectError):
    """Cannot reach OpenProject."""


class OpenProjectAuthError(OpenProjectError):
    """Authentication failed."""


class OpenProjectNotFoundError(OpenProjectError):
    """Resource not found (404)."""


class OpenProjectValidationError(OpenProjectError):
    """Validation error from the API (422)."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_duration_to_hours(iso_duration: str | None) -> float:
    """Convert ISO 8601 duration (PT8H, P3DT8H, P1W2DT4H) to total hours."""
    if not iso_duration:
        return 0.0
    match = re.match(
        r"P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?",
        iso_duration,
    )
    if not match:
        return 0.0
    weeks = int(match.group(1) or 0)
    days = int(match.group(2) or 0)
    hours = int(match.group(3) or 0)
    minutes = int(match.group(4) or 0)
    seconds = int(match.group(5) or 0)
    # OpenProject uses 24h calendar days in ISO 8601 durations
    return weeks * 7 * 24 + days * 24 + hours + minutes / 60 + seconds / 3600


def _hours_to_duration(hours: float) -> str:
    """Convert hours to ISO 8601 duration string (PT<n>H)."""
    if hours <= 0:
        return "PT0H"
    whole = int(hours)
    frac = hours - whole
    if frac > 0:
        minutes = round(frac * 60)
        return f"PT{whole}H{minutes}M"
    return f"PT{whole}H"


def _extract_id_from_href(href: str | None) -> int | None:
    """Extract numeric ID from HAL href like '/api/v3/users/4'."""
    if not href:
        return None
    match = re.search(r"/(\d+)$", href)
    return int(match.group(1)) if match else None


def _link_href(entity: dict, link_name: str) -> str | None:
    """Safely extract href from _links."""
    links = entity.get("_links", {})
    link = links.get(link_name, {})
    if isinstance(link, dict):
        return link.get("href")
    return None


def _link_title(entity: dict, link_name: str) -> str | None:
    """Safely extract title from _links."""
    links = entity.get("_links", {})
    link = links.get(link_name, {})
    if isinstance(link, dict):
        return link.get("title")
    return None


# ---------------------------------------------------------------------------
# API client
# ---------------------------------------------------------------------------

class OpenProjectAPI:
    """Low-level HTTP client for OpenProject REST API v3.

    All methods return plain dicts (parsed HAL+JSON).
    Mutations never modify arguments — they return new data.
    """

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        api_key: str = DEFAULT_API_KEY,
        timeout: int = 30,
    ) -> None:
        self.base_url = base_url.rstrip("/") + "/"
        self.api_key = api_key
        self.timeout = timeout
        self._auth = HTTPBasicAuth("apikey", api_key)
        self._session = requests.Session()
        self._session.auth = self._auth
        self._session.headers.update({
            "Content-Type": "application/json",
            "Accept": "application/hal+json",
        })

    # -- low-level HTTP --------------------------------------------------

    def _url(self, path: str) -> str:
        """Build full URL from relative path."""
        if path.startswith("http"):
            return path
        path = path.lstrip("/")
        return urljoin(self.base_url, path)

    def _request(self, method: str, path: str, **kwargs: Any) -> dict:
        """Execute HTTP request and return parsed JSON."""
        url = self._url(path)
        kwargs.setdefault("timeout", self.timeout)
        try:
            resp = self._session.request(method, url, **kwargs)
        except ConnectionError as exc:
            raise OpenProjectConnectionError(
                f"Cannot connect to OpenProject at {self.base_url}\n"
                "Is the Docker container running?\n"
                "  docker-compose up -d"
            ) from exc
        except Timeout as exc:
            raise OpenProjectConnectionError(
                f"Timeout connecting to {url}"
            ) from exc
        except RequestException as exc:
            raise OpenProjectError(f"Request failed: {exc}") from exc

        if resp.status_code == 204:
            return {}
        if resp.status_code == 401:
            raise OpenProjectAuthError(
                "Authentication failed. Check your API key.\n"
                "Set OPENPROJECT_API_KEY environment variable or pass --api-key."
            )
        if resp.status_code == 404:
            raise OpenProjectNotFoundError(f"Not found: {path}")
        if resp.status_code == 422:
            body = resp.json() if resp.text else {}
            msg = body.get("message", resp.text)
            raise OpenProjectValidationError(f"Validation error: {msg}")
        if resp.status_code >= 400:
            body = resp.json() if resp.text else {}
            msg = body.get("message", f"HTTP {resp.status_code}")
            raise OpenProjectError(f"API error: {msg}")
        if not resp.text:
            return {}
        return resp.json()

    def get(self, path: str, **params: Any) -> dict:
        return self._request("GET", path, params=params)

    def post(self, path: str, data: dict) -> dict:
        return self._request("POST", path, json=data)

    def patch(self, path: str, data: dict) -> dict:
        return self._request("PATCH", path, json=data)

    def delete(self, path: str) -> dict:
        return self._request("DELETE", path)

    # -- connection test -------------------------------------------------

    def ping(self) -> dict:
        """Test connection and return API root info."""
        return self.get("")

    # -- projects --------------------------------------------------------

    def list_projects(self) -> list[dict]:
        resp = self.get("projects")
        return resp.get("_embedded", {}).get("elements", [])

    def get_project(self, project_id: int) -> dict:
        return self.get(f"projects/{project_id}")

    def get_project_by_identifier(self, identifier: str) -> dict:
        """Look up a project by its string identifier."""
        projects = self.list_projects()
        for p in projects:
            if p.get("identifier") == identifier:
                return p
        raise OpenProjectNotFoundError(
            f"Project with identifier '{identifier}' not found"
        )

    def resolve_project_id(self, project_ref: str) -> int:
        """Resolve a project identifier or numeric ID to numeric ID."""
        if project_ref.isdigit():
            return int(project_ref)
        proj = self.get_project_by_identifier(project_ref)
        return proj["id"]

    def create_project(
        self,
        name: str,
        identifier: str | None = None,
        description: str = "",
        public: bool = False,
        parent_id: int | None = None,
    ) -> dict:
        if identifier is None:
            identifier = re.sub(r"[^a-z0-9-]", "-", name.lower()).strip("-")[:100]
        body: dict[str, Any] = {
            "name": name,
            "identifier": identifier,
            "description": {"raw": description},
            "public": public,
        }
        if parent_id is not None:
            body["_links"] = {
                "parent": {"href": f"/api/v3/projects/{parent_id}"}
            }
        return self.post("projects", body)

    def update_project(self, project_id: int, **fields: Any) -> dict:
        return self.patch(f"projects/{project_id}", fields)

    def delete_project(self, project_id: int) -> dict:
        return self.delete(f"projects/{project_id}")

    # -- work packages ---------------------------------------------------

    def list_work_packages(
        self,
        project_id: int | None = None,
        filters: list[dict] | None = None,
        page_size: int = 100,
    ) -> list[dict]:
        if project_id is not None:
            path = f"projects/{project_id}/work_packages"
        else:
            path = "work_packages"
        params: dict[str, Any] = {"pageSize": page_size}
        if filters:
            import json
            params["filters"] = json.dumps(filters)

        # Paginate through all results
        all_elements: list[dict] = []
        offset = 1
        while True:
            params["offset"] = offset
            resp = self.get(path, **params)
            elements = resp.get("_embedded", {}).get("elements", [])
            all_elements.extend(elements)
            total = resp.get("total", 0)
            if len(all_elements) >= total or not elements:
                break
            offset += 1
        return all_elements

    def get_work_package(self, wp_id: int) -> dict:
        return self.get(f"work_packages/{wp_id}")

    def create_work_package(
        self,
        project_id: int,
        subject: str,
        type_id: int = 1,
        status_id: int = 1,
        assignee_id: int | None = None,
        estimated_time: str | None = None,
        start_date: str | None = None,
        due_date: str | None = None,
        parent_id: int | None = None,
        schedule_manually: bool = False,
        priority_id: int | None = None,
        description: str = "",
        percentage_done: int | None = None,
        version_id: int | None = None,
        responsible_id: int | None = None,
        story_points: int | None = None,
    ) -> dict:
        body: dict[str, Any] = {
            "subject": subject,
            "scheduleManually": schedule_manually,
            "description": {"raw": description},
            "_links": {
                "type": {"href": f"/api/v3/types/{type_id}"},
                "status": {"href": f"/api/v3/statuses/{status_id}"},
            },
        }
        if estimated_time:
            body["estimatedTime"] = estimated_time
        if start_date:
            body["startDate"] = start_date
        if due_date:
            body["dueDate"] = due_date
        if schedule_manually and start_date:
            body["scheduleManually"] = True
        if assignee_id:
            body["_links"]["assignee"] = {"href": f"/api/v3/users/{assignee_id}"}
        if parent_id:
            body["_links"]["parent"] = {
                "href": f"/api/v3/work_packages/{parent_id}"
            }
        if priority_id:
            body["_links"]["priority"] = {
                "href": f"/api/v3/priorities/{priority_id}"
            }
        if percentage_done is not None:
            body["percentageDone"] = percentage_done
        if version_id:
            body["_links"]["version"] = {"href": f"/api/v3/versions/{version_id}"}
        if responsible_id:
            body["_links"]["responsible"] = {"href": f"/api/v3/users/{responsible_id}"}
        if story_points is not None:
            body["storyPoints"] = story_points
        return self.post(f"projects/{project_id}/work_packages", body)

    def update_work_package(self, wp_id: int, **fields: Any) -> dict:
        wp = self.get_work_package(wp_id)
        lock_version = wp.get("lockVersion", 0)
        fields["lockVersion"] = lock_version
        return self.patch(f"work_packages/{wp_id}", fields)

    def delete_work_package(self, wp_id: int) -> dict:
        return self.delete(f"work_packages/{wp_id}")

    # -- users -----------------------------------------------------------

    def list_users(self, page_size: int = 200) -> list[dict]:
        all_elements: list[dict] = []
        offset = 1
        while True:
            resp = self.get("users", pageSize=page_size, offset=offset)
            elements = resp.get("_embedded", {}).get("elements", [])
            all_elements.extend(elements)
            total = resp.get("total", 0)
            if len(all_elements) >= total or not elements:
                break
            offset += 1
        return all_elements

    def get_user(self, user_id: int) -> dict:
        return self.get(f"users/{user_id}")

    def create_user(
        self,
        login: str,
        first_name: str,
        last_name: str,
        email: str,
        password: str = "ChangeMe123!",
        admin: bool = False,
    ) -> dict:
        return self.post("users", {
            "login": login,
            "firstName": first_name,
            "lastName": last_name,
            "email": email,
            "password": password,
            "admin": admin,
            "status": "active",
            "language": "en",
        })

    def delete_user(self, user_id: int) -> dict:
        return self.delete(f"users/{user_id}")

    def lock_user(self, user_id: int) -> dict:
        """Lock a user account (alternative when delete is not permitted)."""
        return self.post(f"users/{user_id}/lock", {})

    # -- relations -------------------------------------------------------

    def list_relations(self, page_size: int = 200) -> list[dict]:
        all_elements: list[dict] = []
        offset = 1
        while True:
            resp = self.get("relations", pageSize=page_size, offset=offset)
            elements = resp.get("_embedded", {}).get("elements", [])
            all_elements.extend(elements)
            total = resp.get("total", 0)
            if len(all_elements) >= total or not elements:
                break
            offset += 1
        return all_elements

    def list_wp_relations(self, wp_id: int) -> list[dict]:
        resp = self.get(f"work_packages/{wp_id}/relations")
        return resp.get("_embedded", {}).get("elements", [])

    def create_relation(
        self,
        from_id: int,
        to_id: int,
        relation_type: str = "follows",
        lag: int = 0,
        description: str = "",
    ) -> dict:
        return self.post(f"work_packages/{from_id}/relations", {
            "type": relation_type,
            "lag": lag,
            "description": description,
            "_links": {
                "from": {"href": f"/api/v3/work_packages/{from_id}"},
                "to": {"href": f"/api/v3/work_packages/{to_id}"},
            },
        })

    def delete_relation(self, relation_id: int) -> dict:
        return self.delete(f"relations/{relation_id}")

    # -- memberships -----------------------------------------------------

    def list_memberships(
        self, project_id: int | None = None, page_size: int = 200
    ) -> list[dict]:
        params: dict[str, Any] = {"pageSize": page_size}
        if project_id:
            import json
            params["filters"] = json.dumps([
                {"project": {"operator": "=", "values": [str(project_id)]}}
            ])

        all_elements: list[dict] = []
        offset = 1
        while True:
            params["offset"] = offset
            resp = self.get("memberships", **params)
            elements = resp.get("_embedded", {}).get("elements", [])
            all_elements.extend(elements)
            total = resp.get("total", 0)
            if len(all_elements) >= total or not elements:
                break
            offset += 1
        return all_elements

    def create_membership(
        self,
        project_id: int,
        user_id: int,
        role_ids: list[int] | None = None,
    ) -> dict:
        if role_ids is None:
            role_ids = [3]  # Member role
        return self.post("memberships", {
            "_links": {
                "principal": {"href": f"/api/v3/users/{user_id}"},
                "project": {"href": f"/api/v3/projects/{project_id}"},
                "roles": [{"href": f"/api/v3/roles/{rid}"} for rid in role_ids],
            },
        })

    # -- types, statuses, priorities -------------------------------------

    def list_types(self) -> list[dict]:
        resp = self.get("types")
        return resp.get("_embedded", {}).get("elements", [])

    def list_statuses(self) -> list[dict]:
        resp = self.get("statuses")
        return resp.get("_embedded", {}).get("elements", [])

    def list_priorities(self) -> list[dict]:
        resp = self.get("priorities")
        return resp.get("_embedded", {}).get("elements", [])

    def list_roles(self) -> list[dict]:
        resp = self.get("roles")
        return resp.get("_embedded", {}).get("elements", [])

    # -- versions --------------------------------------------------------

    def list_versions(
        self, project_id: int | None = None, page_size: int = 200
    ) -> list[dict]:
        if project_id is not None:
            path = f"projects/{project_id}/versions"
        else:
            path = "versions"
        resp = self.get(path, pageSize=page_size)
        return resp.get("_embedded", {}).get("elements", [])

    def get_version(self, version_id: int) -> dict:
        return self.get(f"versions/{version_id}")

    def create_version(
        self,
        project_id: int,
        name: str,
        description: str = "",
        status: str = "open",
        start_date: str | None = None,
        end_date: str | None = None,
        sharing: str = "none",
    ) -> dict:
        body: dict[str, Any] = {
            "name": name,
            "status": status,
            "sharing": sharing,
            "_links": {
                "definingProject": {"href": f"/api/v3/projects/{project_id}"},
            },
        }
        if description:
            body["description"] = {"raw": description}
        if start_date:
            body["startDate"] = start_date
        if end_date:
            body["endDate"] = end_date
        return self.post("versions", body)

    def update_version(self, version_id: int, **fields: Any) -> dict:
        return self.patch(f"versions/{version_id}", fields)

    def delete_version(self, version_id: int) -> dict:
        return self.delete(f"versions/{version_id}")

    # -- time entries ----------------------------------------------------

    def list_time_entries(
        self, wp_id: int | None = None, page_size: int = 200
    ) -> list[dict]:
        params: dict[str, Any] = {"pageSize": page_size}
        if wp_id:
            import json
            params["filters"] = json.dumps([
                {"work_package": {"operator": "=", "values": [str(wp_id)]}}
            ])

        all_elements: list[dict] = []
        offset = 1
        while True:
            params["offset"] = offset
            resp = self.get("time_entries", **params)
            elements = resp.get("_embedded", {}).get("elements", [])
            all_elements.extend(elements)
            total = resp.get("total", 0)
            if len(all_elements) >= total or not elements:
                break
            offset += 1
        return all_elements

    def create_time_entry(
        self,
        wp_id: int,
        hours: str,
        spent_on: str,
        comment: str = "",
    ) -> dict:
        body: dict[str, Any] = {
            "hours": hours,
            "spentOn": spent_on,
            "_links": {
                "workPackage": {"href": f"/api/v3/work_packages/{wp_id}"},
            },
        }
        if comment:
            body["comment"] = {"raw": comment}
        return self.post("time_entries", body)

    def delete_time_entry(self, time_entry_id: int) -> dict:
        return self.delete(f"time_entries/{time_entry_id}")

    # -- activities / comments -------------------------------------------

    def list_activities(self, wp_id: int) -> list[dict]:
        resp = self.get(f"work_packages/{wp_id}/activities")
        return resp.get("_embedded", {}).get("elements", [])

    def add_comment(self, wp_id: int, comment: str) -> dict:
        return self.post(f"work_packages/{wp_id}/activities", {
            "comment": {"raw": comment},
        })

    # -- categories ------------------------------------------------------

    def list_categories(self, project_id: int) -> list[dict]:
        resp = self.get(f"projects/{project_id}/categories")
        return resp.get("_embedded", {}).get("elements", [])

    def create_category(self, project_id: int, name: str) -> dict:
        return self.post(f"projects/{project_id}/categories", {"name": name})

    # -- watchers ------------------------------------------------------------

    def list_watchers(self, wp_id: int) -> list[dict]:
        resp = self.get(f"work_packages/{wp_id}/watchers")
        return resp.get("_embedded", {}).get("elements", [])

    def add_watcher(self, wp_id: int, user_id: int) -> dict:
        return self.post(f"work_packages/{wp_id}/watchers", {
            "user": {"href": f"/api/v3/users/{user_id}"},
        })

    def remove_watcher(self, wp_id: int, user_id: int) -> dict:
        return self.delete(f"work_packages/{wp_id}/watchers/{user_id}")

    # -- notifications -------------------------------------------------------

    def list_notifications(self, page_size: int = 200) -> list[dict]:
        resp = self.get("notifications", pageSize=page_size)
        return resp.get("_embedded", {}).get("elements", [])

    def mark_notification_read(self, notification_id: int) -> dict:
        return self.post(f"notifications/{notification_id}/read_ian", {})

    def mark_all_notifications_read(self) -> dict:
        return self.post("notifications/read_ian", {})

    # -- meetings ------------------------------------------------------------

    def list_meetings(
        self, project_id: int | None = None, page_size: int = 200
    ) -> list[dict]:
        params: dict[str, Any] = {"pageSize": page_size}
        if project_id:
            import json
            params["filters"] = json.dumps([
                {"project": {"operator": "=", "values": [str(project_id)]}}
            ])
        resp = self.get("meetings", **params)
        return resp.get("_embedded", {}).get("elements", [])

    def get_meeting(self, meeting_id: int) -> dict:
        return self.get(f"meetings/{meeting_id}")

    def create_meeting(
        self,
        project_id: int,
        title: str,
        start_time: str,
        duration: float = 1.0,
        location: str = "",
    ) -> dict:
        body: dict[str, Any] = {
            "title": title,
            "startTime": start_time,
            "duration": duration,
            "_links": {
                "project": {"href": f"/api/v3/projects/{project_id}"},
            },
        }
        if location:
            body["location"] = location
        return self.post("meetings", body)

    def delete_meeting(self, meeting_id: int) -> dict:
        return self.delete(f"meetings/{meeting_id}")

    # -- news ----------------------------------------------------------------

    def list_news(
        self, project_id: int | None = None, page_size: int = 200
    ) -> list[dict]:
        if project_id is not None:
            path = f"projects/{project_id}/news"
        else:
            path = "news"
        resp = self.get(path, pageSize=page_size)
        return resp.get("_embedded", {}).get("elements", [])

    def get_news(self, news_id: int) -> dict:
        return self.get(f"news/{news_id}")

    def create_news(
        self,
        project_id: int,
        title: str,
        summary: str = "",
        description: str = "",
    ) -> dict:
        body: dict[str, Any] = {
            "title": title,
            "summary": summary,
        }
        if description:
            body["description"] = {"raw": description}
        return self.post(f"projects/{project_id}/news", body)

    # -- documents -----------------------------------------------------------

    def list_documents(
        self, project_id: int | None = None, page_size: int = 200
    ) -> list[dict]:
        if project_id is not None:
            path = f"projects/{project_id}/documents"
        else:
            path = "documents"
        resp = self.get(path, pageSize=page_size)
        return resp.get("_embedded", {}).get("elements", [])

    def get_document(self, document_id: int) -> dict:
        return self.get(f"documents/{document_id}")

    # -- grids / boards ------------------------------------------------------

    def list_grids(self, page_size: int = 200) -> list[dict]:
        resp = self.get("grids", pageSize=page_size)
        return resp.get("_embedded", {}).get("elements", [])

    def get_grid(self, grid_id: int) -> dict:
        return self.get(f"grids/{grid_id}")

    # -- attachments ---------------------------------------------------------

    def list_wp_attachments(self, wp_id: int) -> list[dict]:
        resp = self.get(f"work_packages/{wp_id}/attachments")
        return resp.get("_embedded", {}).get("elements", [])

    def get_attachment(self, attachment_id: int) -> dict:
        return self.get(f"attachments/{attachment_id}")

    def upload_attachment(
        self,
        wp_id: int,
        file_path: str,
        file_name: str,
        description: str = "",
    ) -> dict:
        """Upload a file as an attachment on a work package (multipart)."""
        import json as _json
        url = self._url(f"work_packages/{wp_id}/attachments")
        metadata = {"fileName": file_name}
        if description:
            metadata["description"] = {"raw": description}
        # Multipart upload: override Content-Type (session default is application/json)
        # requests will set correct multipart boundary automatically
        with open(file_path, "rb") as f:
            # Temporarily remove Content-Type so requests sets multipart boundary
            saved_ct = self._session.headers.pop("Content-Type", None)
            try:
                resp = self._session.post(
                    url,
                    files={
                        "metadata": (None, _json.dumps(metadata), "application/json"),
                        "file": (file_name, f),
                    },
                    headers={"Accept": "application/hal+json"},
                    timeout=self.timeout,
                )
            finally:
                if saved_ct:
                    self._session.headers["Content-Type"] = saved_ct
        if resp.status_code == 401:
            raise OpenProjectAuthError("Authentication failed.")
        if resp.status_code >= 400:
            body = resp.json() if resp.text else {}
            msg = body.get("message", f"HTTP {resp.status_code}")
            raise OpenProjectError(f"Upload error: {msg}")
        return resp.json()

    def download_file(self, url: str, output_path: str) -> None:
        """Download a file from a URL to a local path."""
        # Ensure absolute URL (downloadLocation may be relative like /api/v3/...)
        if not url.startswith("http"):
            # Build from host, not from base_url (which includes /api/v3/)
            base = self.base_url.split("/api/v3")[0]
            url = base + url
        resp = self._session.get(url, stream=True, timeout=self.timeout)
        if resp.status_code >= 400:
            raise OpenProjectError(f"Download failed: HTTP {resp.status_code}")
        with open(output_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)

    def delete_attachment(self, attachment_id: int) -> dict:
        return self.delete(f"attachments/{attachment_id}")

    # -- non-working days ----------------------------------------------------

    def list_non_working_days(self, year: int | None = None) -> list[dict]:
        """List non-working days (holidays)."""
        params: dict[str, Any] = {}
        if year:
            import json
            params["filters"] = json.dumps([
                {"date": {"operator": "<>d", "values": [f"{year}-01-01", f"{year}-12-31"]}}
            ])
        resp = self.get("days/non_working", **params)
        return resp.get("_embedded", {}).get("elements", [])

    # -- memberships (extended) ----------------------------------------------

    def delete_membership(self, membership_id: int) -> dict:
        return self.delete(f"memberships/{membership_id}")

    def update_membership(self, membership_id: int, **fields: Any) -> dict:
        return self.patch(f"memberships/{membership_id}", fields)

    # -- time entries (extended) ---------------------------------------------

    def update_time_entry(self, time_entry_id: int, **fields: Any) -> dict:
        entry = self.get(f"time_entries/{time_entry_id}")
        lock_version = entry.get("lockVersion", 0)
        fields["lockVersion"] = lock_version
        return self.patch(f"time_entries/{time_entry_id}", fields)


# ---------------------------------------------------------------------------
# Auto-detection
# ---------------------------------------------------------------------------

def find_openproject_instance(
    api_key: str = DEFAULT_API_KEY,
) -> OpenProjectAPI:
    """Try candidate URLs and return the first working API client."""
    for url in _CANDIDATE_URLS:
        try:
            api = OpenProjectAPI(base_url=url, api_key=api_key)
            info = api.ping()
            if info.get("_type") == "Root":
                return api
        except (OpenProjectError, RequestException):
            continue
    raise OpenProjectConnectionError(
        "Cannot find a running OpenProject instance.\n"
        "Tried: " + ", ".join(_CANDIDATE_URLS) + "\n\n"
        "Start OpenProject with:\n"
        "  cd openproject && docker-compose up -d\n\n"
        "Or set OPENPROJECT_URL environment variable."
    )
