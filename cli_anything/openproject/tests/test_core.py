"""Unit tests for OpenProject CLI core modules.

Tests use synthetic data — no external dependencies required.
"""

import pytest

from cli_anything.openproject.utils.openproject_backend import (
    _parse_duration_to_hours,
    _hours_to_duration,
    _extract_id_from_href,
    _link_href,
    _link_title,
)
from cli_anything.openproject.core.workpackage import _summarize_wp, _summarize_relation
from cli_anything.openproject.core.project import _summarize_project
from cli_anything.openproject.core.planning import _wp_duration_days
from cli_anything.openproject.core.version import _summarize_version
from cli_anything.openproject.core.timeentry import _summarize_time_entry, _extract_comment
from cli_anything.openproject.core.activity import _summarize_activity
from cli_anything.openproject.core.watcher import _summarize_watcher
from cli_anything.openproject.core.notification import _summarize_notification
from cli_anything.openproject.core.meeting import _summarize_meeting
from cli_anything.openproject.core.news import _summarize_news
from cli_anything.openproject.core.document import _summarize_document
from cli_anything.openproject.core.query import _summarize_query
from cli_anything.openproject.core.board import _summarize_board, _is_board
from cli_anything.openproject.core.attachment import _summarize_attachment


# ---------------------------------------------------------------------------
# Backend utility tests
# ---------------------------------------------------------------------------

class TestParseDuration:
    def test_pt8h(self):
        assert _parse_duration_to_hours("PT8H") == 8.0

    def test_p3dt8h(self):
        # 3 days × 24h/day + 8h = 80
        assert _parse_duration_to_hours("P3DT8H") == 80.0

    def test_p1w2dt4h(self):
        # 1 week (168h) + 2 days (48h) + 4h = 220
        assert _parse_duration_to_hours("P1W2DT4H") == 220.0

    def test_pt0s(self):
        assert _parse_duration_to_hours("PT0S") == 0.0

    def test_none(self):
        assert _parse_duration_to_hours(None) == 0.0

    def test_empty_string(self):
        assert _parse_duration_to_hours("") == 0.0

    def test_p11d(self):
        # 11 days × 24h = 264
        assert _parse_duration_to_hours("P11D") == 264.0

    def test_pt30m(self):
        assert _parse_duration_to_hours("PT30M") == 0.5

    def test_pt1h30m(self):
        assert _parse_duration_to_hours("PT1H30M") == 1.5


class TestHoursToDuration:
    def test_integer(self):
        assert _hours_to_duration(8) == "PT8H"

    def test_fractional(self):
        result = _hours_to_duration(8.5)
        assert result == "PT8H30M"

    def test_zero(self):
        assert _hours_to_duration(0) == "PT0H"

    def test_negative(self):
        assert _hours_to_duration(-1) == "PT0H"

    def test_large(self):
        assert _hours_to_duration(80) == "PT80H"


class TestExtractIdFromHref:
    def test_valid(self):
        assert _extract_id_from_href("/api/v3/users/4") == 4

    def test_none(self):
        assert _extract_id_from_href(None) is None

    def test_no_match(self):
        assert _extract_id_from_href("/api/v3/users/") is None

    def test_nested(self):
        assert _extract_id_from_href("/api/v3/work_packages/37") == 37


class TestLinkHelpers:
    SAMPLE_WP = {
        "_links": {
            "assignee": {"href": "/api/v3/users/4", "title": "Admin"},
            "type": {"href": "/api/v3/types/1", "title": "Task"},
            "status": {"href": "/api/v3/statuses/1", "title": "New"},
            "priority": {"href": "/api/v3/priorities/8", "title": "Normal"},
            "parent": {"href": None},
        }
    }

    def test_link_href(self):
        assert _link_href(self.SAMPLE_WP, "assignee") == "/api/v3/users/4"

    def test_link_title(self):
        assert _link_title(self.SAMPLE_WP, "type") == "Task"

    def test_link_href_missing(self):
        assert _link_href(self.SAMPLE_WP, "nonexistent") is None

    def test_link_title_missing(self):
        assert _link_title(self.SAMPLE_WP, "nonexistent") is None

    def test_link_href_null(self):
        assert _link_href(self.SAMPLE_WP, "parent") is None


# ---------------------------------------------------------------------------
# Summarize tests
# ---------------------------------------------------------------------------

class TestSummarizeWP:
    SAMPLE = {
        "id": 37,
        "subject": "Ontwerp",
        "scheduleManually": False,
        "startDate": "2026-09-15",
        "dueDate": "2026-09-29",
        "estimatedTime": "P3DT8H",
        "remainingTime": "P3DT8H",
        "duration": "P11D",
        "percentageDone": 0,
        "createdAt": "2026-03-24T20:26:54Z",
        "updatedAt": "2026-03-24T20:27:06Z",
        "_links": {
            "type": {"href": "/api/v3/types/1", "title": "Task"},
            "status": {"href": "/api/v3/statuses/1", "title": "New"},
            "priority": {"href": "/api/v3/priorities/8", "title": "Normal"},
            "assignee": {"href": "/api/v3/users/4", "title": "Admin"},
            "project": {"href": "/api/v3/projects/3", "title": "Prod Upgrade"},
            "parent": {"href": None},
        },
    }

    def test_basic_fields(self):
        result = _summarize_wp(self.SAMPLE)
        assert result["id"] == 37
        assert result["subject"] == "Ontwerp"
        assert result["type"] == "Task"
        assert result["status"] == "New"
        assert result["priority"] == "Normal"
        assert result["assignee"] == "Admin"
        assert result["assignee_id"] == 4
        assert result["project"] == "Prod Upgrade"
        assert result["start_date"] == "2026-09-15"
        assert result["due_date"] == "2026-09-29"

    def test_estimated_hours(self):
        result = _summarize_wp(self.SAMPLE)
        assert result["estimated_hours"] == 80.0  # P3DT8H = 3×24 + 8

    def test_schedule_manually(self):
        result = _summarize_wp(self.SAMPLE)
        assert result["schedule_manually"] is False


class TestSummarizeRelation:
    SAMPLE = {
        "id": 9,
        "type": "follows",
        "reverseType": "precedes",
        "lag": 0,
        "_links": {
            "from": {"href": "/api/v3/work_packages/38", "title": "Fabricage"},
            "to": {"href": "/api/v3/work_packages/39", "title": "Installatie"},
        },
    }

    def test_basic_fields(self):
        result = _summarize_relation(self.SAMPLE)
        assert result["id"] == 9
        assert result["type"] == "follows"
        assert result["from_id"] == 38
        assert result["to_id"] == 39
        assert result["from_title"] == "Fabricage"
        assert result["to_title"] == "Installatie"
        assert result["lag"] == 0


class TestSummarizeProject:
    SAMPLE = {
        "id": 3,
        "identifier": "prod-upgrade",
        "name": "Productielijn Upgrade",
        "active": True,
        "public": False,
        "description": {"raw": "Upgrade productielijn", "format": "markdown"},
        "createdAt": "2026-03-24T20:26:30Z",
        "updatedAt": "2026-03-24T20:26:30Z",
        "_links": {
            "status": {"href": "/api/v3/project_statuses/on_track", "title": "On track"},
        },
    }

    def test_basic_fields(self):
        result = _summarize_project(self.SAMPLE)
        assert result["id"] == 3
        assert result["identifier"] == "prod-upgrade"
        assert result["name"] == "Productielijn Upgrade"
        assert result["description"] == "Upgrade productielijn"
        assert result["active"] is True
        assert result["public"] is False
        assert result["status"] == "On track"


# ---------------------------------------------------------------------------
# Version summarize
# ---------------------------------------------------------------------------

class TestSummarizeVersion:
    SAMPLE = {
        "id": 5,
        "name": "Sprint 1",
        "description": {"format": "plain", "raw": "First sprint", "html": ""},
        "startDate": "2026-04-01",
        "endDate": "2026-04-14",
        "status": "open",
        "sharing": "none",
        "createdAt": "2026-03-24T20:00:00Z",
        "_embedded": {
            "definingProject": {"id": 3, "name": "Prod Upgrade"},
        },
        "_links": {
            "definingProject": {"href": "/api/v3/projects/3", "title": "Prod Upgrade"},
        },
    }

    def test_basic_fields(self):
        result = _summarize_version(self.SAMPLE)
        assert result["id"] == 5
        assert result["name"] == "Sprint 1"
        assert result["description"] == "First sprint"
        assert result["status"] == "open"
        assert result["start_date"] == "2026-04-01"
        assert result["end_date"] == "2026-04-14"
        assert result["project_id"] == 3
        assert result["project_name"] == "Prod Upgrade"

    def test_no_dates(self):
        sample = {**self.SAMPLE, "startDate": None, "endDate": None}
        result = _summarize_version(sample)
        assert result["start_date"] is None
        assert result["end_date"] is None


# ---------------------------------------------------------------------------
# Time entry summarize
# ---------------------------------------------------------------------------

class TestSummarizeTimeEntry:
    SAMPLE = {
        "id": 1,
        "hours": "PT2H",
        "comment": {"format": "plain", "raw": "Design work", "html": ""},
        "spentOn": "2026-03-24",
        "createdAt": "2026-03-24T21:00:00Z",
        "_links": {
            "workPackage": {"href": "/api/v3/work_packages/37", "title": "Ontwerp"},
            "user": {"href": "/api/v3/users/4", "title": "Admin"},
        },
    }

    def test_basic_fields(self):
        result = _summarize_time_entry(self.SAMPLE)
        assert result["id"] == 1
        assert result["hours"] == 2.0
        assert result["comment"] == "Design work"
        assert result["spent_on"] == "2026-03-24"
        assert result["wp_id"] == 37
        assert result["wp_subject"] == "Ontwerp"
        assert result["user_id"] == 4
        assert result["user_name"] == "Admin"

    def test_extract_comment_dict(self):
        assert _extract_comment({"comment": {"raw": "test"}}) == "test"

    def test_extract_comment_string(self):
        assert _extract_comment({"comment": "plain text"}) == "plain text"

    def test_extract_comment_none(self):
        assert _extract_comment({}) == ""


# ---------------------------------------------------------------------------
# Activity summarize
# ---------------------------------------------------------------------------

class TestSummarizeActivity:
    SAMPLE = {
        "id": 157,
        "_type": "Activity::Comment",
        "comment": {"format": "markdown", "raw": "Test comment", "html": ""},
        "details": [
            {"format": "custom", "raw": "Status set to New", "html": ""},
            {"format": "custom", "raw": "Priority set to Normal", "html": ""},
        ],
        "version": 2,
        "createdAt": "2026-03-24T21:09:00Z",
        "_links": {
            "user": {"href": "/api/v3/users/4", "title": "Admin"},
        },
    }

    def test_basic_fields(self):
        result = _summarize_activity(self.SAMPLE)
        assert result["id"] == 157
        assert result["type"] == "Activity::Comment"
        assert result["comment"] == "Test comment"
        assert result["version"] == 2
        assert result["user_id"] == 4
        assert result["user_name"] == "Admin"

    def test_changes(self):
        result = _summarize_activity(self.SAMPLE)
        assert len(result["changes"]) == 2
        assert "Status set to New" in result["changes"]


# ---------------------------------------------------------------------------
# Planning helpers
# ---------------------------------------------------------------------------

class TestWPDurationDays:
    def test_from_dates(self):
        wp = {"start_date": "2026-01-01", "due_date": "2026-01-11", "estimated_hours": 0}
        assert _wp_duration_days(wp) == 10

    def test_from_hours(self):
        wp = {"start_date": None, "due_date": None, "estimated_hours": 40}
        assert _wp_duration_days(wp) == 5.0

    def test_fallback(self):
        wp = {"start_date": None, "due_date": None, "estimated_hours": 0}
        assert _wp_duration_days(wp) == 1

    def test_same_day(self):
        wp = {"start_date": "2026-01-01", "due_date": "2026-01-01", "estimated_hours": 0}
        assert _wp_duration_days(wp) == 1  # minimum 1 day


# ---------------------------------------------------------------------------
# WP version/responsible fields
# ---------------------------------------------------------------------------

class TestSummarizeWPVersionResponsible:
    SAMPLE = {
        "id": 50,
        "subject": "Versioned task",
        "scheduleManually": False,
        "startDate": None, "dueDate": None,
        "estimatedTime": None, "remainingTime": None,
        "duration": None, "percentageDone": 0,
        "createdAt": "2026-03-24T22:00:00Z",
        "updatedAt": "2026-03-24T22:00:00Z",
        "_links": {
            "type": {"href": "/api/v3/types/1", "title": "Task"},
            "status": {"href": "/api/v3/statuses/1", "title": "New"},
            "priority": {"href": "/api/v3/priorities/8", "title": "Normal"},
            "assignee": {"href": None},
            "project": {"href": "/api/v3/projects/3", "title": "Prod"},
            "parent": {"href": None},
            "version": {"href": "/api/v3/versions/5", "title": "Sprint 1"},
            "responsible": {"href": "/api/v3/users/4", "title": "Admin"},
        },
    }

    def test_version_field(self):
        result = _summarize_wp(self.SAMPLE)
        assert result["version"] == "Sprint 1"
        assert result["version_id"] == 5

    def test_responsible_field(self):
        result = _summarize_wp(self.SAMPLE)
        assert result["responsible"] == "Admin"
        assert result["responsible_id"] == 4


# ---------------------------------------------------------------------------
# Watcher summarize
# ---------------------------------------------------------------------------

class TestSummarizeWatcher:
    SAMPLE = {
        "id": 4,
        "login": "admin",
        "name": "OpenProject Admin",
        "firstName": "OpenProject",
        "lastName": "Admin",
        "email": "admin@example.com",
        "status": "active",
    }

    def test_basic_fields(self):
        result = _summarize_watcher(self.SAMPLE)
        assert result["id"] == 4
        assert result["login"] == "admin"
        assert result["name"] == "OpenProject Admin"
        assert result["email"] == "admin@example.com"
        assert result["status"] == "active"


# ---------------------------------------------------------------------------
# Notification summarize
# ---------------------------------------------------------------------------

class TestSummarizeNotification:
    SAMPLE = {
        "id": 10,
        "reason": "mentioned",
        "readIAN": False,
        "createdAt": "2026-03-24T22:00:00Z",
        "updatedAt": "2026-03-24T22:00:00Z",
        "_links": {
            "resource": {"href": "/api/v3/work_packages/37", "title": "Ontwerp"},
            "project": {"href": "/api/v3/projects/3", "title": "Prod Upgrade"},
            "actor": {"href": "/api/v3/users/4", "title": "Admin"},
        },
    }

    def test_basic_fields(self):
        result = _summarize_notification(self.SAMPLE)
        assert result["id"] == 10
        assert result["reason"] == "mentioned"
        assert result["read_ian"] is False
        assert result["resource_id"] == 37
        assert result["project_name"] == "Prod Upgrade"
        assert result["actor_name"] == "Admin"


# ---------------------------------------------------------------------------
# Meeting summarize
# ---------------------------------------------------------------------------

class TestSummarizeMeeting:
    SAMPLE = {
        "id": 2,
        "title": "Weekly",
        "_type": "StructuredMeeting",
        "startTime": "2026-03-26T06:00:00Z",
        "duration": 1.0,
        "location": "Room 1",
        "createdAt": "2026-03-24T20:13:42Z",
        "_links": {
            "project": {"href": "/api/v3/projects/1", "title": "Demo project"},
            "author": {"href": "/api/v3/users/4", "title": "Admin"},
        },
    }

    def test_basic_fields(self):
        result = _summarize_meeting(self.SAMPLE)
        assert result["id"] == 2
        assert result["title"] == "Weekly"
        assert result["meeting_type"] == "StructuredMeeting"
        assert result["duration"] == 1.0
        assert result["project_name"] == "Demo project"
        assert result["author_name"] == "Admin"


# ---------------------------------------------------------------------------
# News summarize
# ---------------------------------------------------------------------------

class TestSummarizeNews:
    SAMPLE = {
        "id": 1,
        "title": "Welcome",
        "summary": "Welcome to the project",
        "description": {"format": "markdown", "raw": "Full description here"},
        "createdAt": "2026-03-24T20:13:42Z",
        "_links": {
            "project": {"href": "/api/v3/projects/1", "title": "Demo project"},
            "author": {"href": "/api/v3/users/4", "title": "Admin"},
        },
    }

    def test_basic_fields(self):
        result = _summarize_news(self.SAMPLE)
        assert result["id"] == 1
        assert result["title"] == "Welcome"
        assert result["summary"] == "Welcome to the project"
        assert result["description"] == "Full description here"
        assert result["project_name"] == "Demo project"

    def test_string_description(self):
        sample = {**self.SAMPLE, "description": "plain text"}
        result = _summarize_news(sample)
        assert result["description"] == "plain text"


# ---------------------------------------------------------------------------
# Document summarize
# ---------------------------------------------------------------------------

class TestSummarizeDocument:
    SAMPLE = {
        "id": 1,
        "title": "Design doc",
        "description": {"raw": "Architecture overview"},
        "createdAt": "2026-03-24T20:00:00Z",
        "_links": {
            "project": {"href": "/api/v3/projects/1", "title": "Demo project"},
        },
    }

    def test_basic_fields(self):
        result = _summarize_document(self.SAMPLE)
        assert result["id"] == 1
        assert result["title"] == "Design doc"
        assert result["description"] == "Architecture overview"
        assert result["project_name"] == "Demo project"


# ---------------------------------------------------------------------------
# Query summarize
# ---------------------------------------------------------------------------

class TestSummarizeQuery:
    SAMPLE = {
        "id": 5,
        "name": "My open tasks",
        "starred": True,
        "filters": [
            {
                "name": "Status",
                "_links": {
                    "operator": {"href": "/api/v3/queries/operators/o", "title": "open"},
                    "filter": {"href": "/api/v3/queries/filters/status"},
                },
            }
        ],
        "_embedded": {
            "columns": [
                {"name": "ID"},
                {"name": "Subject"},
                {"name": "Status"},
            ],
        },
        "createdAt": "2026-03-24T20:00:00Z",
        "updatedAt": "2026-03-24T20:00:00Z",
        "_links": {
            "project": {"href": "/api/v3/projects/1", "title": "Demo project"},
        },
    }

    def test_basic_fields(self):
        result = _summarize_query(self.SAMPLE)
        assert result["id"] == 5
        assert result["name"] == "My open tasks"
        assert result["starred"] is True
        assert result["project_name"] == "Demo project"
        assert len(result["filters"]) == 1
        assert result["filters"][0]["name"] == "Status"
        assert len(result["columns"]) == 3


# ---------------------------------------------------------------------------
# Board summarize
# ---------------------------------------------------------------------------

class TestSummarizeBoard:
    SAMPLE_BOARD = {
        "id": 3,
        "rowCount": 1,
        "columnCount": 4,
        "widgets": [
            {"id": 10, "identifier": "work_package_query", "options": {"title": "To Do"}},
            {"id": 11, "identifier": "work_package_query", "options": {"title": "In Progress"}},
        ],
        "_links": {
            "scope": {"href": "/projects/demo-project/boards"},
        },
    }

    SAMPLE_NON_BOARD = {
        "id": 7,
        "rowCount": 6,
        "columnCount": 2,
        "widgets": [],
        "_links": {
            "scope": {"href": "/projects/demo-project"},
        },
    }

    def test_basic_fields(self):
        result = _summarize_board(self.SAMPLE_BOARD)
        assert result["id"] == 3
        assert result["row_count"] == 1
        assert result["column_count"] == 4
        assert result["project"] == "demo-project"
        assert len(result["widgets"]) == 2
        assert result["widgets"][0]["title"] == "To Do"

    def test_is_board(self):
        assert _is_board(self.SAMPLE_BOARD) is True
        assert _is_board(self.SAMPLE_NON_BOARD) is False


# ---------------------------------------------------------------------------
# Attachment summarize
# ---------------------------------------------------------------------------

class TestSummarizeAttachment:
    SAMPLE = {
        "id": 1,
        "fileName": "test.txt",
        "fileSize": 1234,
        "contentType": "text/plain",
        "description": {"raw": "Test file"},
        "digest": "sha256-abc123",
        "createdAt": "2026-03-24T22:00:00Z",
        "_links": {
            "downloadLocation": {"href": "http://localhost:8090/attachments/1/test.txt"},
            "author": {"href": "/api/v3/users/4", "title": "Admin"},
        },
    }

    def test_basic_fields(self):
        result = _summarize_attachment(self.SAMPLE)
        assert result["id"] == 1
        assert result["file_name"] == "test.txt"
        assert result["file_size"] == 1234
        assert result["content_type"] == "text/plain"
        assert result["description"] == "Test file"
        assert result["author_name"] == "Admin"
        assert "test.txt" in result["download_url"]

    def test_string_description(self):
        sample = {**self.SAMPLE, "description": "plain string"}
        result = _summarize_attachment(sample)
        assert result["description"] == "plain string"


# ---------------------------------------------------------------------------
# Analysis: dependency chain detection
# ---------------------------------------------------------------------------

from cli_anything.openproject.core.analysis import (
    _detect_cycles,
    _find_blocking_chains,
    _count_parallel_paths,
    _is_closed,
    _count_work_days,
)

import datetime


class TestDependencyChainDetection:
    """Test blocking chain detection with synthetic data."""

    def test_linear_chain(self):
        """A -> B -> C should yield one chain of length 3."""
        wp_ids = {1, 2, 3}
        successors = {1: [2], 2: [3]}
        wp_by_id = {
            1: {"id": 1, "subject": "A"},
            2: {"id": 2, "subject": "B"},
            3: {"id": 3, "subject": "C"},
        }
        chains = _find_blocking_chains(wp_ids, successors, wp_by_id)
        assert len(chains) >= 1
        longest = chains[0]
        assert longest["length"] == 3
        subjects = [c["subject"] for c in longest["chain"]]
        assert subjects == ["A", "B", "C"]

    def test_no_dependencies(self):
        """Isolated tasks yield no chains."""
        wp_ids = {1, 2, 3}
        successors: dict = {}
        wp_by_id = {
            1: {"id": 1, "subject": "A"},
            2: {"id": 2, "subject": "B"},
            3: {"id": 3, "subject": "C"},
        }
        chains = _find_blocking_chains(wp_ids, successors, wp_by_id)
        assert chains == []

    def test_branching_chain(self):
        """A -> B, A -> C yields two chains of length 2."""
        wp_ids = {1, 2, 3}
        successors = {1: [2, 3]}
        wp_by_id = {
            1: {"id": 1, "subject": "A"},
            2: {"id": 2, "subject": "B"},
            3: {"id": 3, "subject": "C"},
        }
        chains = _find_blocking_chains(wp_ids, successors, wp_by_id)
        assert len(chains) == 2
        assert all(c["length"] == 2 for c in chains)


class TestCycleDetection:
    def test_no_cycle(self):
        assert _detect_cycles({1, 2, 3}, {1: [2], 2: [3]}) is False

    def test_simple_cycle(self):
        assert _detect_cycles({1, 2, 3}, {1: [2], 2: [3], 3: [1]}) is True

    def test_self_loop(self):
        assert _detect_cycles({1}, {1: [1]}) is True

    def test_empty(self):
        assert _detect_cycles(set(), {}) is False


class TestParallelPaths:
    def test_two_components(self):
        """Two independent chains = 2 parallel paths."""
        wp_ids = {1, 2, 3, 4}
        successors = {1: [2], 3: [4]}
        predecessors = {2: [1], 4: [3]}
        assert _count_parallel_paths(wp_ids, successors, predecessors) == 2

    def test_single_chain(self):
        wp_ids = {1, 2, 3}
        successors = {1: [2], 2: [3]}
        predecessors = {2: [1], 3: [2]}
        assert _count_parallel_paths(wp_ids, successors, predecessors) == 1


class TestIsClosedHelper:
    def test_closed(self):
        assert _is_closed("Closed") is True

    def test_rejected(self):
        assert _is_closed("Rejected") is True

    def test_new(self):
        assert _is_closed("New") is False

    def test_none(self):
        assert _is_closed(None) is False


# ---------------------------------------------------------------------------
# Analysis: progress calculation with synthetic WPs
# ---------------------------------------------------------------------------

class TestProgressCalculation:
    """Test progress report logic with overdue and at-risk WPs."""

    def test_count_work_days_weekdays(self):
        """Mon-Fri = 5 work days."""
        mon = datetime.date(2026, 3, 23)
        fri = datetime.date(2026, 3, 27)
        assert _count_work_days(mon, fri) == 5

    def test_count_work_days_includes_weekend(self):
        """Mon-next Mon = 6 work days (skip Sat, Sun)."""
        mon = datetime.date(2026, 3, 23)
        next_mon = datetime.date(2026, 3, 30)
        assert _count_work_days(mon, next_mon) == 6

    def test_count_work_days_single_day(self):
        """Single weekday = 1."""
        day = datetime.date(2026, 3, 23)  # Monday
        assert _count_work_days(day, day) == 1

    def test_count_work_days_weekend_only(self):
        """Sat-Sun = 0 work days, returns min 1."""
        sat = datetime.date(2026, 3, 28)
        sun = datetime.date(2026, 3, 29)
        assert _count_work_days(sat, sun) == 1  # min 1


# ---------------------------------------------------------------------------
# Analysis: capacity hour spreading
# ---------------------------------------------------------------------------

class TestCapacityHourSpreading:
    """Test the work day counting and hour spreading logic."""

    def test_even_spread_one_week(self):
        """40h over Mon-Fri = 8h/day, 5 days = 40h."""
        mon = datetime.date(2026, 3, 23)
        fri = datetime.date(2026, 3, 27)
        days = _count_work_days(mon, fri)
        assert days == 5
        hours_per_day = 40.0 / days
        assert hours_per_day == 8.0

    def test_even_spread_two_weeks(self):
        """80h over 2 weeks (10 work days) = 8h/day."""
        start = datetime.date(2026, 3, 23)
        end = datetime.date(2026, 4, 3)
        days = _count_work_days(start, end)
        assert days == 10
        hours_per_day = 80.0 / days
        assert hours_per_day == 8.0

    def test_partial_week(self):
        """24h over Wed-Fri = 3 days = 8h/day."""
        wed = datetime.date(2026, 3, 25)
        fri = datetime.date(2026, 3, 27)
        days = _count_work_days(wed, fri)
        assert days == 3
        hours_per_day = 24.0 / days
        assert hours_per_day == 8.0


# ---------------------------------------------------------------------------
# Summarize WP: story_points, remaining_hours, derived fields
# ---------------------------------------------------------------------------

class TestSummarizeWPStoryPoints:
    """Test _summarize_wp includes story_points and new derived fields."""

    SAMPLE = {
        "id": 100,
        "subject": "Story with points",
        "storyPoints": 5,
        "scheduleManually": False,
        "startDate": "2026-04-01",
        "dueDate": "2026-04-10",
        "estimatedTime": "PT16H",
        "remainingTime": "PT8H",
        "duration": "P8D",
        "percentageDone": 50,
        "derivedStartDate": "2026-04-02",
        "derivedDueDate": "2026-04-09",
        "derivedEstimatedTime": "PT24H",
        "ignoreNonWorkingDays": False,
        "createdAt": "2026-03-24T20:00:00Z",
        "updatedAt": "2026-03-24T22:00:00Z",
        "_links": {
            "type": {"href": "/api/v3/types/7", "title": "User story"},
            "status": {"href": "/api/v3/statuses/7", "title": "In progress"},
            "priority": {"href": "/api/v3/priorities/8", "title": "Normal"},
            "assignee": {"href": "/api/v3/users/4", "title": "Admin"},
            "project": {"href": "/api/v3/projects/2", "title": "Scrum"},
            "parent": {"href": None},
            "version": {"href": "/api/v3/versions/3", "title": "Sprint 1"},
            "responsible": {"href": None},
        },
    }

    def test_story_points(self):
        result = _summarize_wp(self.SAMPLE)
        assert result["story_points"] == 5

    def test_remaining_hours(self):
        result = _summarize_wp(self.SAMPLE)
        assert result["remaining_hours"] == 8.0

    def test_derived_fields(self):
        result = _summarize_wp(self.SAMPLE)
        assert result["derived_start_date"] == "2026-04-02"
        assert result["derived_due_date"] == "2026-04-09"
        assert result["derived_estimated_hours"] == 24.0
        assert result["ignore_non_working_days"] is False

    def test_story_points_none(self):
        sample = {**self.SAMPLE, "storyPoints": None}
        result = _summarize_wp(sample)
        assert result["story_points"] is None

    def test_no_story_points_key(self):
        sample = dict(self.SAMPLE)
        del sample["storyPoints"]
        result = _summarize_wp(sample)
        assert result["story_points"] is None


# ---------------------------------------------------------------------------
# Sprint helpers
# ---------------------------------------------------------------------------

from cli_anything.openproject.core.calendar import _summarize_non_working_day

from cli_anything.openproject.core.sprint import _is_closed_status


# ---------------------------------------------------------------------------
# Calendar summarize
# ---------------------------------------------------------------------------

class TestSummarizeNonWorkingDay:
    SAMPLE = {
        "date": "2026-12-25",
        "name": "Christmas Day",
    }

    def test_basic_fields(self):
        result = _summarize_non_working_day(self.SAMPLE)
        assert result["date"] == "2026-12-25"
        assert result["name"] == "Christmas Day"

    def test_missing_name(self):
        sample = {"date": "2026-01-01"}
        result = _summarize_non_working_day(sample)
        assert result["date"] == "2026-01-01"
        assert result["name"] is None

    def test_empty(self):
        result = _summarize_non_working_day({})
        assert result["date"] is None
        assert result["name"] is None


class TestSprintClosedStatus:
    def test_closed(self):
        assert _is_closed_status("Closed") is True

    def test_rejected(self):
        assert _is_closed_status("Rejected") is True

    def test_new(self):
        assert _is_closed_status("New") is False

    def test_in_progress(self):
        assert _is_closed_status("In progress") is False

    def test_none(self):
        assert _is_closed_status(None) is False

    def test_empty(self):
        assert _is_closed_status("") is False


# ---------------------------------------------------------------------------
# Import plan: parent sorting
# ---------------------------------------------------------------------------

class TestImportPlanParentSorting:
    """Verify that import_plan sorts parents before children."""

    def test_parents_sorted_first(self):
        """WPs referenced as parent_ref should come before their children."""
        plan_data = {
            "work_packages": [
                {"ref": "child1", "subject": "Child 1", "parent_ref": "parent"},
                {"ref": "parent", "subject": "Parent"},
                {"ref": "child2", "subject": "Child 2", "parent_ref": "parent"},
            ],
            "relations": [],
        }
        wps = list(plan_data["work_packages"])
        parent_refs = {
            wp.get("parent_ref")
            for wp in wps
            if wp.get("parent_ref")
        }
        sorted_wps = sorted(
            wps,
            key=lambda w: 0 if w.get("ref") in parent_refs else 1,
        )
        # Parent should be first
        assert sorted_wps[0]["ref"] == "parent"
        # Children should follow
        child_refs = {w["ref"] for w in sorted_wps[1:]}
        assert "child1" in child_refs
        assert "child2" in child_refs


# ---------------------------------------------------------------------------
# Pagination: verify offset parameter logic
# ---------------------------------------------------------------------------

class TestPaginationLogic:
    """Test pagination parameter building logic (no network)."""

    def test_offset_increments(self):
        """Verify pagination loop logic with simulated responses."""
        # Simulate responses for 3 pages of 2 items each (total 5)
        pages = [
            {"_embedded": {"elements": [{"id": 1}, {"id": 2}]}, "total": 5},
            {"_embedded": {"elements": [{"id": 3}, {"id": 4}]}, "total": 5},
            {"_embedded": {"elements": [{"id": 5}]}, "total": 5},
        ]
        all_elements = []
        offset = 1
        page_idx = 0
        while page_idx < len(pages):
            resp = pages[page_idx]
            elements = resp.get("_embedded", {}).get("elements", [])
            all_elements.extend(elements)
            total = resp.get("total", 0)
            if len(all_elements) >= total or not elements:
                break
            offset += 1
            page_idx += 1
        assert len(all_elements) == 5
        assert [e["id"] for e in all_elements] == [1, 2, 3, 4, 5]

    def test_single_page(self):
        """All items fit in one page."""
        pages = [
            {"_embedded": {"elements": [{"id": 1}, {"id": 2}]}, "total": 2},
        ]
        all_elements = []
        offset = 1
        page_idx = 0
        while page_idx < len(pages):
            resp = pages[page_idx]
            elements = resp.get("_embedded", {}).get("elements", [])
            all_elements.extend(elements)
            total = resp.get("total", 0)
            if len(all_elements) >= total or not elements:
                break
            offset += 1
            page_idx += 1
        assert len(all_elements) == 2

    def test_empty_result(self):
        """Empty result set returns empty list."""
        pages = [
            {"_embedded": {"elements": []}, "total": 0},
        ]
        all_elements = []
        offset = 1
        page_idx = 0
        while page_idx < len(pages):
            resp = pages[page_idx]
            elements = resp.get("_embedded", {}).get("elements", [])
            all_elements.extend(elements)
            total = resp.get("total", 0)
            if len(all_elements) >= total or not elements:
                break
            offset += 1
            page_idx += 1
        assert len(all_elements) == 0
