"""Session state management for the OpenProject CLI.

A session tracks the active API connection, cached lookup data,
and a 50-level undo/redo stack of deep-copy snapshots.
"""

from __future__ import annotations

import copy
import json
import time
from pathlib import Path
from typing import Any, Optional

from cli_anything.openproject.utils.openproject_backend import (
    OpenProjectAPI,
    DEFAULT_BASE_URL,
    DEFAULT_API_KEY,
)


MAX_UNDO_DEPTH = 50
SESSION_DIR = Path.home() / ".cli-anything-openproject" / "sessions"


class Session:
    """Stateful OpenProject CLI session.

    Holds the API client, cached lookup data, and undo/redo history.
    """

    def __init__(
        self,
        session_id: Optional[str] = None,
        base_url: str = DEFAULT_BASE_URL,
        api_key: str = DEFAULT_API_KEY,
    ) -> None:
        self.session_id: str = session_id or f"session_{int(time.time())}"
        self.base_url: str = base_url
        self.api_key: str = api_key

        self.api: OpenProjectAPI = OpenProjectAPI(
            base_url=base_url,
            api_key=api_key,
        )

        self._cache: dict[str, Any] = {}
        self._undo_stack: list[dict[str, Any]] = []
        self._redo_stack: list[dict[str, Any]] = []

        # Cached lookups for types, statuses, priorities
        self._types: list[dict] | None = None
        self._statuses: list[dict] | None = None
        self._priorities: list[dict] | None = None
        self._roles: list[dict] | None = None

    # -- Cache -----------------------------------------------------------

    def get_cache(self, key: str) -> Any:
        return self._cache.get(key)

    def set_cache(self, key: str, value: Any) -> None:
        self._cache[key] = copy.deepcopy(value)

    def clear_cache(self) -> None:
        self._cache.clear()
        self._types = None
        self._statuses = None
        self._priorities = None
        self._roles = None

    # -- Undo / Redo -----------------------------------------------------

    def checkpoint(self, label: str = "") -> None:
        """Save current cache state to the undo stack."""
        snapshot = {
            "label": label,
            "timestamp": time.time(),
            "data": copy.deepcopy(self._cache),
        }
        self._undo_stack.append(snapshot)
        if len(self._undo_stack) > MAX_UNDO_DEPTH:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def undo(self) -> str:
        if not self._undo_stack:
            return "Nothing to undo."
        snapshot = self._undo_stack.pop()
        self._redo_stack.append({
            "label": "before undo",
            "timestamp": time.time(),
            "data": copy.deepcopy(self._cache),
        })
        self._cache = snapshot["data"]
        return f"Undone: {snapshot['label']}"

    def redo(self) -> str:
        if not self._redo_stack:
            return "Nothing to redo."
        snapshot = self._redo_stack.pop()
        self._undo_stack.append({
            "label": "before redo",
            "timestamp": time.time(),
            "data": copy.deepcopy(self._cache),
        })
        self._cache = snapshot["data"]
        return f"Redone: {snapshot['label']}"

    # -- Lookup caches ---------------------------------------------------

    def get_types(self) -> list[dict]:
        if self._types is None:
            self._types = self.api.list_types()
        return self._types

    def get_statuses(self) -> list[dict]:
        if self._statuses is None:
            self._statuses = self.api.list_statuses()
        return self._statuses

    def get_priorities(self) -> list[dict]:
        if self._priorities is None:
            self._priorities = self.api.list_priorities()
        return self._priorities

    def get_roles(self) -> list[dict]:
        if self._roles is None:
            self._roles = self.api.list_roles()
        return self._roles

    def resolve_type_id(self, name_or_id: str) -> int:
        """Resolve type name or ID to numeric ID."""
        if name_or_id.isdigit():
            return int(name_or_id)
        for t in self.get_types():
            if t["name"].lower() == name_or_id.lower():
                return t["id"]
        raise ValueError(
            f"Unknown type '{name_or_id}'. Available: "
            + ", ".join(t["name"] for t in self.get_types())
        )

    def resolve_status_id(self, name_or_id: str) -> int:
        if name_or_id.isdigit():
            return int(name_or_id)
        for s in self.get_statuses():
            if s["name"].lower() == name_or_id.lower():
                return s["id"]
        raise ValueError(
            f"Unknown status '{name_or_id}'. Available: "
            + ", ".join(s["name"] for s in self.get_statuses())
        )

    def resolve_priority_id(self, name_or_id: str) -> int:
        if name_or_id.isdigit():
            return int(name_or_id)
        for p in self.get_priorities():
            if p["name"].lower() == name_or_id.lower():
                return p["id"]
        raise ValueError(
            f"Unknown priority '{name_or_id}'. Available: "
            + ", ".join(p["name"] for p in self.get_priorities())
        )

    # -- Persistence -----------------------------------------------------

    def save(self) -> Path:
        SESSION_DIR.mkdir(parents=True, exist_ok=True)
        path = SESSION_DIR / f"{self.session_id}.json"
        data = {
            "session_id": self.session_id,
            "base_url": self.base_url,
            "api_key": self.api_key,
            "cache": self._cache,
            "saved_at": time.time(),
        }
        path.write_text(json.dumps(data, indent=2, default=str))
        return path

    @classmethod
    def load(cls, session_id: str) -> "Session":
        path = SESSION_DIR / f"{session_id}.json"
        if not path.exists():
            raise FileNotFoundError(f"Session file not found: {path}")
        data = json.loads(path.read_text())
        session = cls(
            session_id=data["session_id"],
            base_url=data["base_url"],
            api_key=data["api_key"],
        )
        session._cache = data.get("cache", {})
        return session

    def __repr__(self) -> str:
        return (
            f"Session(id={self.session_id!r}, "
            f"base_url={self.base_url!r}, "
            f"cache_keys={list(self._cache.keys())})"
        )
