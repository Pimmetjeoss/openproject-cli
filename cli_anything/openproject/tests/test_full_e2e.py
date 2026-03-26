"""E2E tests for OpenProject CLI — uses the real OpenProject API.

Requires OpenProject running at http://localhost:8090 with a valid API key.
No graceful degradation — tests fail if OpenProject is not available.
"""

import json
import os
import subprocess
import sys
import tempfile
import time

import pytest

from cli_anything.openproject.core.session import Session
from cli_anything.openproject.core import (
    project as proj_mod,
    workpackage as wp_mod,
    user as user_mod,
    relation as rel_mod,
    membership as mem_mod,
    planning as plan_mod,
    export as export_mod,
    version as ver_mod,
    timeentry as time_mod,
    activity as act_mod,
    category as cat_mod,
    watcher as watch_mod,
    notification as notif_mod,
    meeting as meet_mod,
    news as news_mod,
    document as doc_mod,
    query as query_mod,
    board as board_mod,
    attachment as attach_mod,
    analysis as analysis_mod,
    sprint as sprint_mod,
    calendar as cal_mod,
    import_plan as import_plan_mod,
)
from cli_anything.openproject.utils.openproject_backend import (
    OpenProjectError,
    OpenProjectNotFoundError,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def session():
    """Create a session connected to the real OpenProject."""
    s = Session()
    # Verify connection
    root = s.api.ping()
    assert root.get("_type") == "Root", "Cannot connect to OpenProject"
    return s


@pytest.fixture
def tmp_dir():
    with tempfile.TemporaryDirectory() as d:
        yield d


@pytest.fixture
def test_project(session):
    """Create a test project with unique ID and clean up after."""
    uid = str(int(time.time() * 1000))[-8:]
    proj = proj_mod.create_project(
        session,
        name=f"CLI Test {uid}",
        identifier=f"cli-test-{uid}",
        description="Automated test project",
    )
    yield proj
    try:
        proj_mod.delete_project(session, str(proj["id"]))
    except OpenProjectError:
        pass  # Already deleted


@pytest.fixture
def test_user(session):
    """Create a test user with unique login and clean up after."""
    uid = str(int(time.time() * 1000))[-8:]
    user = user_mod.create_user(
        session,
        login=f"test.e2e.{uid}",
        first_name="E2E",
        last_name=f"Worker{uid}",
        email=f"e2e.{uid}@test.local",
    )
    yield user
    try:
        user_mod.delete_user(session, user["id"])
    except OpenProjectError:
        pass


# ---------------------------------------------------------------------------
# Connection tests
# ---------------------------------------------------------------------------

class TestConnection:
    def test_ping(self, session):
        root = session.api.ping()
        assert root["_type"] == "Root"
        assert "coreVersion" in root
        print(f"\n  OpenProject v{root['coreVersion']}")

    def test_list_types(self, session):
        types = session.get_types()
        assert len(types) > 0
        names = [t["name"] for t in types]
        assert "Task" in names
        print(f"\n  Types: {', '.join(names)}")

    def test_list_statuses(self, session):
        statuses = session.get_statuses()
        assert len(statuses) > 0
        names = [s["name"] for s in statuses]
        assert "New" in names

    def test_list_priorities(self, session):
        priorities = session.get_priorities()
        assert len(priorities) > 0
        names = [p["name"] for p in priorities]
        assert "Normal" in names


# ---------------------------------------------------------------------------
# Project CRUD
# ---------------------------------------------------------------------------

class TestProjectCRUD:
    def test_create_and_delete(self, session):
        proj = proj_mod.create_project(
            session,
            name="Temp Project",
            identifier="temp-project-crud-test",
        )
        assert proj["id"] > 0
        assert proj["name"] == "Temp Project"
        print(f"\n  Created project ID: {proj['id']}")

        result = proj_mod.delete_project(session, str(proj["id"]))
        assert result["deleted"] is True

    def test_list_projects(self, session):
        projects = proj_mod.list_projects(session)
        assert isinstance(projects, list)
        assert len(projects) > 0
        print(f"\n  Found {len(projects)} projects")


# ---------------------------------------------------------------------------
# Work Package CRUD
# ---------------------------------------------------------------------------

class TestWorkPackageCRUD:
    def test_create_with_estimates(self, session, test_project):
        wp = wp_mod.create_work_package(
            session,
            project_ref=str(test_project["id"]),
            subject="Design Phase",
            estimated_hours=40,
            start_date="2026-06-01",
            due_date="2026-06-12",
            schedule_manually=True,
        )
        assert wp["id"] > 0
        assert wp["subject"] == "Design Phase"
        assert wp["estimated_hours"] == 40.0  # PT40H -> P1DT16H -> 1×24+16 = 40h
        assert wp["start_date"] == "2026-06-01"
        print(f"\n  Created WP ID: {wp['id']} ({wp['subject']}, est={wp['estimated_hours']}h)")

    def test_update_work_package(self, session, test_project):
        wp = wp_mod.create_work_package(
            session,
            project_ref=str(test_project["id"]),
            subject="Task to Update",
            estimated_hours=8,
            schedule_manually=True,
        )
        updated = wp_mod.update_work_package(
            session,
            wp["id"],
            subject="Updated Task",
            status="In progress",
        )
        assert updated["subject"] == "Updated Task"
        assert updated["status"] == "In progress"
        print(f"\n  Updated WP {wp['id']}: status={updated['status']}")

    def test_tree_view(self, session, test_project):
        parent = wp_mod.create_work_package(
            session,
            project_ref=str(test_project["id"]),
            subject="Parent Task",
            schedule_manually=True,
        )
        child = wp_mod.create_work_package(
            session,
            project_ref=str(test_project["id"]),
            subject="Child Task",
            parent_id=parent["id"],
            schedule_manually=True,
        )
        tree = wp_mod.build_tree(session, project_ref=str(test_project["id"]))
        assert len(tree) > 0
        # Find parent in tree
        parent_node = next((n for n in tree if n["id"] == parent["id"]), None)
        assert parent_node is not None
        assert len(parent_node.get("children", [])) > 0
        print(f"\n  Tree: {parent['subject']} -> {child['subject']}")


# ---------------------------------------------------------------------------
# Relations / Dependencies
# ---------------------------------------------------------------------------

class TestRelations:
    def test_follows_relation(self, session, test_project):
        wp1 = wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Predecessor", estimated_hours=16,
            start_date="2026-06-01", due_date="2026-06-05",
            schedule_manually=True,
        )
        wp2 = wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Successor", estimated_hours=24,
            schedule_manually=True,
        )
        rel = rel_mod.add_relation(
            session,
            from_id=wp2["id"],
            to_id=wp1["id"],
            relation_type="follows",
        )
        assert rel["type"] == "follows"
        assert rel["from_id"] == wp2["id"]
        assert rel["to_id"] == wp1["id"]
        print(f"\n  Relation: WP {wp2['id']} follows WP {wp1['id']}")

    def test_list_relations(self, session):
        rels = rel_mod.list_relations(session)
        assert isinstance(rels, list)
        print(f"\n  Found {len(rels)} relations")


# ---------------------------------------------------------------------------
# User / Machine management
# ---------------------------------------------------------------------------

class TestUserManagement:
    def test_create_user(self, session):
        uid = str(int(time.time() * 1000))[-8:]
        user = user_mod.create_user(
            session,
            login=f"test.user.{uid}",
            first_name="Test",
            last_name=f"User{uid}",
            email=f"test.user.{uid}@test.local",
        )
        assert user["id"] > 0
        assert user["login"] == f"test.user.{uid}"
        assert user["is_machine"] is False
        print(f"\n  Created user ID: {user['id']} ({user['login']})")

        # Cleanup
        user_mod.delete_user(session, user["id"])

    def test_create_machine(self, session):
        uid = str(int(time.time() * 1000))[-8:]
        machine = user_mod.create_machine(session, name=f"test-cnc-{uid}")
        assert machine["id"] > 0
        assert machine["login"] == f"machine.test-cnc-{uid}"
        assert machine["is_machine"] is True
        print(f"\n  Created machine ID: {machine['id']} ({machine['login']})")

        # Cleanup
        user_mod.delete_user(session, machine["id"])


# ---------------------------------------------------------------------------
# Personnel planning workflow
# ---------------------------------------------------------------------------

class TestPersonnelPlanning:
    def test_full_personnel_workflow(self, session, test_project):
        uid = str(int(time.time() * 1000))[-8:]
        # Create workers
        worker1 = user_mod.create_user(
            session, f"test.planner.w1.{uid}", "Alice", f"Engineer{uid}",
            f"alice.{uid}@test.local",
        )
        worker2 = user_mod.create_user(
            session, f"test.planner.w2.{uid}", "Bob", f"Technician{uid}",
            f"bob.{uid}@test.local",
        )

        try:
            # Add to project
            mem_mod.add_membership(session, str(test_project["id"]), worker1["id"])
            mem_mod.add_membership(session, str(test_project["id"]), worker2["id"])

            # Create tasks and assign
            task1 = wp_mod.create_work_package(
                session, str(test_project["id"]),
                "Engineering Design", estimated_hours=40,
                assignee_id=worker1["id"],
                start_date="2026-07-01", due_date="2026-07-12",
                schedule_manually=True,
            )
            task2 = wp_mod.create_work_package(
                session, str(test_project["id"]),
                "Installation", estimated_hours=24,
                assignee_id=worker2["id"],
                start_date="2026-07-13", due_date="2026-07-18",
                schedule_manually=True,
            )

            assert task1["assignee_id"] == worker1["id"]
            assert task2["assignee_id"] == worker2["id"]

            # Check workload
            workload = user_mod.get_user_workload(
                session, project_ref=str(test_project["id"])
            )
            assert len(workload) >= 2
            w1_load = next((w for w in workload if w["user_id"] == worker1["id"]), None)
            assert w1_load is not None
            assert w1_load["total_estimated_hours"] == 40.0
            print(f"\n  Alice: {w1_load['total_estimated_hours']}h")

            w2_load = next((w for w in workload if w["user_id"] == worker2["id"]), None)
            assert w2_load is not None
            assert w2_load["total_estimated_hours"] == 24.0
            print(f"  Bob: {w2_load['total_estimated_hours']}h")

        finally:
            # Cleanup
            user_mod.delete_user(session, worker1["id"])
            user_mod.delete_user(session, worker2["id"])


# ---------------------------------------------------------------------------
# Machine planning workflow
# ---------------------------------------------------------------------------

class TestMachinePlanning:
    def test_machine_workflow(self, session, test_project):
        uid = str(int(time.time() * 1000))[-8:]
        machine = user_mod.create_machine(session, f"test-lathe-{uid}")

        try:
            mem_mod.add_membership(session, str(test_project["id"]), machine["id"])

            task = wp_mod.create_work_package(
                session, str(test_project["id"]),
                "Lathing Operation", estimated_hours=16,
                assignee_id=machine["id"],
                start_date="2026-07-01", due_date="2026-07-03",
                schedule_manually=True,
            )
            assert task["assignee_id"] == machine["id"]

            machines = user_mod.list_machines(session)
            assert any(m["login"] == machine["login"] for m in machines)
            print(f"\n  Machine task: {task['subject']} assigned to {machine['login']}")

        finally:
            user_mod.delete_user(session, machine["id"])


# ---------------------------------------------------------------------------
# Planning tools
# ---------------------------------------------------------------------------

class TestPlanning:
    def test_critical_path(self, session, test_project):
        # Create chain: A -> B -> C
        a = wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Phase A", estimated_hours=16,
            start_date="2026-08-01", due_date="2026-08-05",
            schedule_manually=True,
        )
        b = wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Phase B", estimated_hours=24,
            start_date="2026-08-06", due_date="2026-08-12",
            schedule_manually=True,
        )
        c = wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Phase C", estimated_hours=8,
            start_date="2026-08-13", due_date="2026-08-14",
            schedule_manually=True,
        )

        # B follows A, C follows B
        rel_mod.add_relation(session, b["id"], a["id"], "follows")
        rel_mod.add_relation(session, c["id"], b["id"], "follows")

        result = plan_mod.compute_critical_path(
            session, project_ref=str(test_project["id"])
        )
        path = result["critical_path"]
        assert len(path) >= 2
        assert result["total_duration_days"] > 0
        print(f"\n  Critical path: {len(path)} nodes, {result['total_duration_days']} days")

    def test_gantt_chart(self, session, test_project):
        wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Gantt Task 1", estimated_hours=16,
            start_date="2026-08-01", due_date="2026-08-05",
            schedule_manually=True,
        )
        wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Gantt Task 2", estimated_hours=24,
            start_date="2026-08-06", due_date="2026-08-15",
            schedule_manually=True,
        )

        chart = plan_mod.generate_gantt(
            session, project_ref=str(test_project["id"])
        )
        assert "Gantt Task 1" in chart
        assert "Gantt Task 2" in chart
        assert "█" in chart
        # Use sys.stdout.buffer for Unicode on Windows (cp1252 can't encode █)
        sys.stdout.buffer.write(f"\n{chart}\n".encode("utf-8", errors="replace"))


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

class TestExport:
    def test_export_json(self, session, test_project, tmp_dir):
        wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Export Test Task", estimated_hours=8,
            schedule_manually=True,
        )

        output_path = os.path.join(tmp_dir, "export.json")
        result = export_mod.export_json(
            session, str(test_project["id"]), output_path
        )
        assert result["exported"] is True
        assert result["file_size"] > 0
        assert os.path.exists(output_path)

        with open(output_path) as f:
            data = json.load(f)
        assert "project" in data
        assert "work_packages" in data
        assert len(data["work_packages"]) > 0
        print(f"\n  JSON export: {output_path} ({result['file_size']:,} bytes)")

    def test_export_csv(self, session, test_project, tmp_dir):
        wp_mod.create_work_package(
            session, str(test_project["id"]),
            "CSV Test Task", estimated_hours=4,
            schedule_manually=True,
        )

        output_path = os.path.join(tmp_dir, "export.csv")
        result = export_mod.export_csv(
            session, str(test_project["id"]), output_path
        )
        assert result["exported"] is True
        assert result["row_count"] > 0
        assert os.path.exists(output_path)
        print(f"\n  CSV export: {output_path} ({result['file_size']:,} bytes, {result['row_count']} rows)")


# ---------------------------------------------------------------------------
# Version (sprint/milestone) management
# ---------------------------------------------------------------------------

class TestVersionManagement:
    def test_version_lifecycle(self, session, test_project):
        """Create, list, update, delete a version."""
        v = ver_mod.create_version(
            session, str(test_project["id"]),
            name="Sprint Alpha",
            description="First sprint",
            start_date="2026-04-01",
            end_date="2026-04-14",
        )
        assert v["id"] > 0
        assert v["name"] == "Sprint Alpha"
        assert v["status"] == "open"
        assert v["start_date"] == "2026-04-01"
        print(f"\n  Created version ID: {v['id']} ({v['name']})")

        # List
        versions = ver_mod.list_versions(session, project_ref=str(test_project["id"]))
        assert any(ver["id"] == v["id"] for ver in versions)

        # Show
        detail = ver_mod.get_version(session, v["id"])
        assert detail["name"] == "Sprint Alpha"

        # Update
        updated = ver_mod.update_version(session, v["id"], name="Sprint Alpha v2", status="closed")
        assert updated["name"] == "Sprint Alpha v2"
        assert updated["status"] == "closed"
        print(f"  Updated: name={updated['name']}, status={updated['status']}")

        # Delete
        result = ver_mod.delete_version(session, v["id"])
        assert result["deleted"] is True


# ---------------------------------------------------------------------------
# Time entry management
# ---------------------------------------------------------------------------

class TestTimeEntryManagement:
    def test_log_and_delete_time(self, session, test_project):
        """Log time on a WP, verify summary, then delete."""
        wp = wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Time Tracking Task", estimated_hours=8,
            schedule_manually=True,
        )

        entry = time_mod.log_time(
            session, wp["id"],
            hours=2.5,
            spent_on="2026-03-24",
            comment="Design review",
        )
        assert entry["id"] > 0
        assert entry["hours"] == 2.5
        assert entry["comment"] == "Design review"
        assert entry["wp_id"] == wp["id"]
        print(f"\n  Logged {entry['hours']}h on WP {wp['id']}")

        # List
        entries = time_mod.list_time_entries(session, wp_id=wp["id"])
        assert len(entries) >= 1
        assert any(e["id"] == entry["id"] for e in entries)

        # Summary
        summary = time_mod.get_time_summary(session, wp_id=wp["id"])
        assert summary["total_hours"] >= 2.5
        assert summary["total_entries"] >= 1
        print(f"  Summary: {summary['total_hours']}h, {summary['total_entries']} entries")

        # Delete
        result = time_mod.delete_time_entry(session, entry["id"])
        assert result["deleted"] is True


# ---------------------------------------------------------------------------
# Activity / comments
# ---------------------------------------------------------------------------

class TestActivityManagement:
    def test_list_activities_and_add_comment(self, session, test_project):
        """View activity history and add a comment."""
        wp = wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Activity Test Task",
            schedule_manually=True,
        )

        # List initial activities (should have creation activity)
        activities = act_mod.list_activities(session, wp["id"])
        assert len(activities) >= 1
        print(f"\n  Initial activities: {len(activities)}")

        # Add comment
        comment = act_mod.add_comment(session, wp["id"], "CLI test comment")
        assert comment["id"] > 0
        assert comment["comment"] == "CLI test comment"
        print(f"  Added comment ID: {comment['id']}")

        # Verify comment shows in activities
        # Note: OpenProject may update existing activity rather than creating a new one
        activities_after = act_mod.list_activities(session, wp["id"])
        assert len(activities_after) >= 1
        comments = [a for a in activities_after if a.get("comment")]
        assert any("CLI test comment" in c["comment"] for c in comments)


# ---------------------------------------------------------------------------
# Category management
# ---------------------------------------------------------------------------

class TestCategoryManagement:
    def test_list_categories(self, session, test_project):
        """List categories (may be empty, but shouldn't error)."""
        cats = cat_mod.list_categories(session, str(test_project["id"]))
        assert isinstance(cats, list)
        print(f"\n  Categories: {len(cats)}")


# ---------------------------------------------------------------------------
# Project update
# ---------------------------------------------------------------------------

class TestProjectUpdate:
    def test_update_project(self, session, test_project):
        """Update project name and description."""
        updated = proj_mod.update_project(
            session, str(test_project["id"]),
            name="Updated CLI Test",
            description="Updated description",
        )
        assert updated["name"] == "Updated CLI Test"
        assert updated["description"] == "Updated description"
        print(f"\n  Updated project: {updated['name']}")


# ---------------------------------------------------------------------------
# Watcher management
# ---------------------------------------------------------------------------

class TestWatcherManagement:
    def test_add_list_remove_watcher(self, session, test_project):
        """Add admin as watcher, list, remove."""
        wp = wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Watcher Test Task", schedule_manually=True,
        )
        admin_id = 4  # Default admin user

        # Add watcher
        result = watch_mod.add_watcher(session, wp["id"], admin_id)
        assert result["added"] is True
        print(f"\n  Added watcher {admin_id} to WP {wp['id']}")

        # List watchers
        watchers = watch_mod.list_watchers(session, wp["id"])
        assert isinstance(watchers, list)
        assert any(w["id"] == admin_id for w in watchers)
        print(f"  Watchers: {len(watchers)}")

        # Remove watcher
        result = watch_mod.remove_watcher(session, wp["id"], admin_id)
        assert result["removed"] is True


# ---------------------------------------------------------------------------
# Notification management
# ---------------------------------------------------------------------------

class TestNotificationManagement:
    def test_list_notifications(self, session):
        """List notifications (may be empty)."""
        notifications = notif_mod.list_notifications(session)
        assert isinstance(notifications, list)
        print(f"\n  Notifications: {len(notifications)}")

    def test_mark_all_read(self, session):
        """Mark all notifications as read (no-op if empty)."""
        result = notif_mod.mark_all_read(session)
        assert result["marked_all_read"] is True


# ---------------------------------------------------------------------------
# Meeting management
# ---------------------------------------------------------------------------

class TestMeetingManagement:
    def test_list_meetings(self, session):
        """List meetings (at least 1 should exist — Weekly)."""
        meetings = meet_mod.list_meetings(session)
        assert isinstance(meetings, list)
        assert len(meetings) >= 1
        print(f"\n  Meetings: {len(meetings)}")

    def test_show_meeting(self, session):
        """Show existing meeting details."""
        meetings = meet_mod.list_meetings(session)
        if meetings:
            detail = meet_mod.get_meeting(session, meetings[0]["id"])
            assert detail["id"] == meetings[0]["id"]
            assert detail["title"] is not None
            print(f"\n  Meeting: {detail['title']} ({detail['meeting_type']})")


# ---------------------------------------------------------------------------
# News management
# ---------------------------------------------------------------------------

class TestNewsManagement:
    def test_list_news(self, session):
        """List news (at least 2 should exist from demo data)."""
        news_list = news_mod.list_news(session)
        assert isinstance(news_list, list)
        assert len(news_list) >= 1
        print(f"\n  News items: {len(news_list)}")

    def test_show_news(self, session):
        """Show first news item."""
        news_list = news_mod.list_news(session)
        if news_list:
            detail = news_mod.get_news(session, news_list[0]["id"])
            assert detail["id"] == news_list[0]["id"]
            print(f"\n  News: {detail['title']}")


# ---------------------------------------------------------------------------
# Document management
# ---------------------------------------------------------------------------

class TestDocumentManagement:
    def test_list_documents(self, session):
        """List documents (may be empty)."""
        docs = doc_mod.list_documents(session)
        assert isinstance(docs, list)
        print(f"\n  Documents: {len(docs)}")


# ---------------------------------------------------------------------------
# Query management
# ---------------------------------------------------------------------------

class TestQueryManagement:
    def test_list_queries(self, session):
        """List saved queries (should have demo queries)."""
        queries = query_mod.list_queries(session)
        assert isinstance(queries, list)
        assert len(queries) > 0
        print(f"\n  Queries: {len(queries)}")

    def test_show_query(self, session):
        """Show first query details."""
        queries = query_mod.list_queries(session)
        if queries:
            detail = query_mod.get_query(session, queries[0]["id"])
            assert detail["id"] == queries[0]["id"]
            assert "filters" in detail
            print(f"\n  Query: {detail['name']} ({len(detail['filters'])} filters)")


# ---------------------------------------------------------------------------
# Board management
# ---------------------------------------------------------------------------

class TestBoardManagement:
    def test_list_boards(self, session):
        """List Kanban boards (should have demo boards)."""
        boards = board_mod.list_boards(session)
        assert isinstance(boards, list)
        assert len(boards) > 0
        print(f"\n  Boards: {len(boards)}")

    def test_show_board(self, session):
        """Show first board details."""
        boards = board_mod.list_boards(session)
        if boards:
            detail = board_mod.get_board(session, boards[0]["id"])
            assert detail["id"] == boards[0]["id"]
            print(f"\n  Board {detail['id']}: {len(detail['widgets'])} widgets")


# ---------------------------------------------------------------------------
# Attachment management
# ---------------------------------------------------------------------------

class TestAttachmentManagement:
    def test_upload_list_download_delete(self, session, test_project, tmp_dir):
        """Full attachment lifecycle: upload, list, download, delete."""
        wp = wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Attachment Test Task", schedule_manually=True,
        )

        # Create a test file
        test_file = os.path.join(tmp_dir, "test_attachment.txt")
        with open(test_file, "w") as f:
            f.write("OpenProject CLI test content\n")

        # Upload
        att = attach_mod.upload_attachment(
            session, wp["id"], test_file, description="Test file"
        )
        assert att["id"] > 0
        assert att["file_name"] == "test_attachment.txt"
        print(f"\n  Uploaded: {att['file_name']} (ID: {att['id']})")

        # List
        attachments = attach_mod.list_attachments(session, wp["id"])
        assert len(attachments) >= 1
        assert any(a["id"] == att["id"] for a in attachments)

        # Download
        dl_dir = os.path.join(tmp_dir, "downloads")
        os.makedirs(dl_dir, exist_ok=True)
        dl_result = attach_mod.download_attachment(session, att["id"], dl_dir)
        assert dl_result["downloaded"] is True
        assert os.path.exists(dl_result["output_path"])
        with open(dl_result["output_path"]) as f:
            content = f.read()
        assert "OpenProject CLI test content" in content
        print(f"  Downloaded to: {dl_result['output_path']}")

        # Delete
        result = attach_mod.delete_attachment(session, att["id"])
        assert result["deleted"] is True


# ---------------------------------------------------------------------------
# Membership CRUD (extended)
# ---------------------------------------------------------------------------

class TestMembershipCRUD:
    def test_add_and_delete_membership(self, session, test_project, test_user):
        """Add user to project, then remove."""
        mem = mem_mod.add_membership(
            session, str(test_project["id"]), test_user["id"]
        )
        assert mem["id"] > 0
        assert mem["user_id"] == test_user["id"]
        print(f"\n  Added membership ID: {mem['id']}")

        # Delete
        result = mem_mod.delete_membership(session, mem["id"])
        assert result["deleted"] is True
        print(f"  Deleted membership {mem['id']}")


# ---------------------------------------------------------------------------
# Category create
# ---------------------------------------------------------------------------

class TestCategoryCreate:
    def test_list_categories_on_demo(self, session):
        """List categories on demo project (create not supported via API v3)."""
        # Note: Category creation via REST API v3 returns 404 — managed via web UI only
        cats = cat_mod.list_categories(session, "1")  # Demo project
        assert isinstance(cats, list)
        print(f"\n  Categories on demo project: {len(cats)}")


# ---------------------------------------------------------------------------
# WP version assignment
# ---------------------------------------------------------------------------

class TestWPVersionAssignment:
    def test_assign_wp_to_version(self, session, test_project):
        """Create version, create WP, assign WP to version."""
        v = ver_mod.create_version(
            session, str(test_project["id"]),
            name="Sprint V Test",
            start_date="2026-04-01",
            end_date="2026-04-14",
        )

        wp = wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Version Assigned Task", schedule_manually=True,
        )

        # Assign to version
        updated = wp_mod.update_work_package(
            session, wp["id"], version_id=v["id"]
        )
        assert updated["version"] == "Sprint V Test"
        assert updated["version_id"] == v["id"]
        print(f"\n  WP {wp['id']} assigned to version '{v['name']}'")

        # Unassign
        updated2 = wp_mod.update_work_package(
            session, wp["id"], version_id=0
        )
        assert updated2["version_id"] is None

        # Cleanup
        ver_mod.delete_version(session, v["id"])


# ---------------------------------------------------------------------------
# WP responsible field
# ---------------------------------------------------------------------------

class TestWPResponsible:
    def test_set_responsible(self, session, test_project):
        """Set responsible on a WP (admin must be member)."""
        admin_id = 4

        # Add admin as member first
        try:
            mem_mod.add_membership(session, str(test_project["id"]), admin_id)
        except OpenProjectError:
            pass  # May already be a member

        wp = wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Responsible Test Task",
            responsible_id=admin_id,
            schedule_manually=True,
        )
        assert wp["responsible_id"] == admin_id
        assert wp["responsible"] is not None
        print(f"\n  WP {wp['id']} responsible: {wp['responsible']}")

        # Update to unassign
        updated = wp_mod.update_work_package(
            session, wp["id"], responsible_id=0
        )
        assert updated["responsible_id"] is None


# ---------------------------------------------------------------------------
# Time entry update
# ---------------------------------------------------------------------------

class TestTimeEntryUpdate:
    def test_update_time_entry(self, session, test_project):
        """Log time, update it, verify."""
        wp = wp_mod.create_work_package(
            session, str(test_project["id"]),
            "Time Update Task", schedule_manually=True,
        )
        entry = time_mod.log_time(
            session, wp["id"], hours=1.0,
            spent_on="2026-03-24", comment="Original",
        )
        assert entry["hours"] == 1.0

        # Update hours and comment
        updated = time_mod.update_time_entry(
            session, entry["id"],
            hours=2.5, comment="Updated comment",
        )
        assert updated["hours"] == 2.5
        assert updated["comment"] == "Updated comment"
        print(f"\n  Updated time entry {entry['id']}: {updated['hours']}h")

        # Cleanup
        time_mod.delete_time_entry(session, entry["id"])


# ---------------------------------------------------------------------------
# CLI subprocess tests
# ---------------------------------------------------------------------------

def _resolve_cli(name):
    """Resolve installed CLI command; falls back to python -m for dev."""
    import shutil
    force = os.environ.get("CLI_ANYTHING_FORCE_INSTALLED", "").strip() == "1"
    path = shutil.which(name)
    if path:
        print(f"[_resolve_cli] Using installed command: {path}")
        return [path]
    if force:
        raise RuntimeError(f"{name} not found in PATH. Install with: pip install -e .")
    module = "cli_anything.openproject.openproject_cli"
    print(f"[_resolve_cli] Falling back to: {sys.executable} -m {module}")
    return [sys.executable, "-m", module]


class TestCLISubprocess:
    CLI_BASE = _resolve_cli("cli-anything-openproject")

    def _run(self, args, check=True):
        return subprocess.run(
            self.CLI_BASE + args,
            capture_output=True, text=True,
            check=check,
        )

    def test_help(self):
        result = self._run(["--help"])
        assert result.returncode == 0
        assert "OpenProject CLI" in result.stdout

    def test_info_json(self):
        result = self._run(["--json", "info"])
        assert result.returncode == 0
        data = json.loads(result.stdout)
        assert "instance_name" in data
        assert "core_version" in data
        print(f"\n  Instance: {data['instance_name']} v{data['core_version']}")

    def test_project_list_json(self):
        result = self._run(["--json", "project", "list"])
        assert result.returncode == 0
        data = json.loads(result.stdout)
        assert isinstance(data, list)
        assert len(data) > 0
        print(f"\n  Found {len(data)} projects via subprocess")

    def test_wp_list_json(self):
        result = self._run(["--json", "wp", "list"])
        assert result.returncode == 0
        data = json.loads(result.stdout)
        assert isinstance(data, list)

    def test_user_list_json(self):
        result = self._run(["--json", "user", "list"])
        assert result.returncode == 0
        data = json.loads(result.stdout)
        assert isinstance(data, list)

    def test_full_workflow_subprocess(self, tmp_dir):
        """Full workflow via CLI subprocess: create project, add WP, export, delete."""
        uid = str(int(time.time() * 1000))[-8:]
        # Create project
        result = self._run([
            "--json", "project", "create",
            "--name", f"CLI Subprocess {uid}",
            "--identifier", f"cli-sub-{uid}",
        ])
        assert result.returncode == 0
        proj = json.loads(result.stdout)
        proj_id = str(proj["id"])
        print(f"\n  Created project {proj_id} via subprocess")

        try:
            # Create work package
            result = self._run([
                "--json", "wp", "create",
                "-p", proj_id,
                "-s", "Subprocess WP",
                "-e", "8",
                "--manual-schedule",
            ])
            assert result.returncode == 0
            wp = json.loads(result.stdout)
            assert wp["subject"] == "Subprocess WP"
            print(f"  Created WP {wp['id']} via subprocess")

            # Export JSON
            export_path = os.path.join(tmp_dir, "subprocess_export.json")
            result = self._run([
                "--json", "export", "json",
                "-p", proj_id,
                "-o", export_path,
            ])
            assert result.returncode == 0
            assert os.path.exists(export_path)
            print(f"  Exported to {export_path}")

        finally:
            # Delete project
            self._run([
                "--json", "project", "delete",
                proj_id, "-y",
            ], check=False)


# ---------------------------------------------------------------------------
# Dependency Analysis (Advanced Planning)
# ---------------------------------------------------------------------------

class TestDependencyAnalysis:
    def test_dependency_analysis(self, session):
        """Run on prod-upgrade project (id=3) which has dependencies."""
        result = analysis_mod.dependency_analysis(session, "3")
        assert isinstance(result, dict)
        assert result["total_tasks"] > 0
        assert isinstance(result["blocked_tasks"], list)
        assert isinstance(result["blocking_chains"], list)
        assert isinstance(result["orphaned_tasks"], list)
        assert isinstance(result["has_cycles"], bool)
        assert isinstance(result["parallel_paths"], int)
        print(f"\n  Dependency analysis on prod-upgrade:")
        print(f"    Tasks: {result['total_tasks']}, Relations: {result['total_relations']}")
        print(f"    Blocked: {len(result['blocked_tasks'])}, Chains: {len(result['blocking_chains'])}")
        print(f"    Orphans: {len(result['orphaned_tasks'])}, Cycles: {result['has_cycles']}")

        # prod-upgrade should have some blocking chains (it has dependency chains)
        if result["blocking_chains"]:
            longest = result["blocking_chains"][0]
            print(f"    Longest chain: {longest['length']} tasks")
            assert longest["length"] >= 2


# ---------------------------------------------------------------------------
# Progress Report (Advanced Planning)
# ---------------------------------------------------------------------------

class TestProgressReport:
    def test_progress_report(self, session):
        """Run on demo project (id=1), verify status counts."""
        result = analysis_mod.progress_report(session, "1")
        assert isinstance(result, dict)
        assert result["total_tasks"] > 0
        assert isinstance(result["by_status"], dict)
        assert isinstance(result["by_type"], dict)
        assert isinstance(result["completion"], dict)
        assert isinstance(result["timeline"], dict)
        assert "tasks_done" in result["completion"]
        assert "tasks_total" in result["completion"]
        assert "percentage" in result["completion"]
        assert "on_schedule" in result["timeline"]
        assert "overdue" in result["timeline"]
        assert "at_risk" in result["timeline"]
        print(f"\n  Progress report on demo project:")
        print(f"    Tasks: {result['total_tasks']}")
        print(f"    By status: {result['by_status']}")
        comp = result["completion"]
        print(f"    Completion: {comp['tasks_done']}/{comp['tasks_total']} ({comp['percentage']}%)")


# ---------------------------------------------------------------------------
# Capacity Report (Advanced Planning)
# ---------------------------------------------------------------------------

class TestCapacityReport:
    def test_capacity_report(self, session):
        """Run on Scrum project (id=2), verify user data structure."""
        result = analysis_mod.capacity_report(session, "2", weeks=4)
        assert isinstance(result, dict)
        assert result["hours_per_day"] == 8
        assert result["hours_per_week"] == 40
        assert result["weeks"] == 4
        assert "start_date" in result
        assert "end_date" in result
        assert isinstance(result["users"], list)
        assert isinstance(result["summary"], dict)
        assert "total_assigned" in result["summary"]
        assert "total_available" in result["summary"]
        assert "overloaded_users" in result["summary"]
        print(f"\n  Capacity report on Scrum project:")
        print(f"    Users: {len(result['users'])}")
        for u in result["users"]:
            assert "user_id" in u
            assert "user_name" in u
            assert "weeks" in u
            assert len(u["weeks"]) == 4
            assert "total_assigned" in u
            assert "total_available" in u
            assert "avg_utilization" in u
            print(f"    {u['user_name']}: {u['total_assigned']}h assigned, {u['avg_utilization']}% avg util")


# ---------------------------------------------------------------------------
# Timeline View (Advanced Planning)
# ---------------------------------------------------------------------------

class TestTimelineView:
    def test_timeline_view(self, session):
        """Run on demo project (id=1), verify milestones list."""
        result = analysis_mod.timeline_view(session, "1")
        assert isinstance(result, dict)
        assert "milestones" in result
        assert "phases" in result
        assert isinstance(result["milestones"], list)
        assert isinstance(result["phases"], list)
        print(f"\n  Timeline view on demo project:")
        print(f"    Milestones: {len(result['milestones'])}")
        print(f"    Phases: {len(result['phases'])}")
        # Demo project should have milestones (Release v1.0, v1.1, v2.0)
        if result["milestones"]:
            for m in result["milestones"]:
                assert "id" in m
                assert "subject" in m
                assert "due_date" in m
                assert "status" in m
                print(f"      [{m['id']}] {m['subject']} — {m['due_date']} ({m['status']})")
            milestone_subjects = [m["subject"] for m in result["milestones"]]
            # Check that at least one Release milestone exists
            has_release = any("Release" in s or "release" in s.lower() for s in milestone_subjects)
            if has_release:
                print("    Found Release milestones.")


# ---------------------------------------------------------------------------
# Sprint Planning
# ---------------------------------------------------------------------------

class TestSprintPlanning:
    """Test sprint planning functions against the Scrum project (id=2)."""

    def test_sprint_summary(self, session):
        """Call sprint_summary on Sprint 1 (version 3), verify structure."""
        result = sprint_mod.sprint_summary(session, 3)
        assert "version" in result
        assert result["version"]["name"] == "Sprint 1"
        assert "total_story_points" in result
        assert "completed_story_points" in result
        assert "total_tasks" in result
        assert "completed_tasks" in result
        assert "total_estimated_hours" in result
        assert "work_packages" in result
        assert isinstance(result["work_packages"], list)
        print(f"\n  Sprint 1 summary:")
        print(f"    Tasks: {result['completed_tasks']}/{result['total_tasks']}")
        print(f"    SP: {result['completed_story_points']}/{result['total_story_points']}")
        print(f"    Estimated: {result['total_estimated_hours']:.0f}h")
        print(f"    WPs: {len(result['work_packages'])}")

    def test_velocity(self, session):
        """Call velocity on the Scrum project (id=2), verify returns sprint data."""
        result = sprint_mod.velocity(session, "2")
        assert isinstance(result, list)
        assert len(result) > 0
        for entry in result:
            assert "sprint" in entry
            assert "version_id" in entry
            assert "completed_sp" in entry
            assert "total_sp" in entry
            assert "completion_pct" in entry
            assert "status" in entry
        sprint_names = [r["sprint"] for r in result]
        print(f"\n  Velocity sprints: {', '.join(sprint_names)}")
        for r in result:
            print(f"    {r['sprint']}: {r['completed_sp']}/{r['total_sp']} SP ({r['completion_pct']}%)")

    def test_sprint_board(self, session):
        """Call sprint_board on Sprint 1 (version 3), verify columns."""
        result = sprint_mod.sprint_board(session, 3)
        assert "sprint" in result
        assert result["sprint"] == "Sprint 1"
        assert "columns" in result
        assert isinstance(result["columns"], dict)
        total_wps = sum(len(wps) for wps in result["columns"].values())
        print(f"\n  Sprint 1 board:")
        for col_name, col_wps in result["columns"].items():
            print(f"    {col_name} ({len(col_wps)}): "
                  + ", ".join(f"[{wp['id']}]" for wp in col_wps))
        assert total_wps >= 0  # May have WPs or not

    def test_burndown(self, session):
        """Call sprint_burndown on Sprint 1 (version 3), verify structure."""
        result = sprint_mod.sprint_burndown(session, 3)
        assert "sprint_name" in result
        assert result["sprint_name"] == "Sprint 1"
        assert "total_sp" in result
        assert "completed_sp" in result
        assert "remaining_sp" in result
        assert "burndown" in result
        assert isinstance(result["burndown"], list)
        print(f"\n  Sprint 1 burndown:")
        print(f"    Total SP: {result['total_sp']}")
        print(f"    Completed SP: {result['completed_sp']}")
        print(f"    Remaining SP: {result['remaining_sp']}")
        print(f"    Burndown points: {len(result['burndown'])}")

    def test_story_points_in_wp_summary(self, session):
        """Verify story_points are included in WP summaries from sprint."""
        result = sprint_mod.sprint_summary(session, 3)
        wps = result["work_packages"]
        # Check that story_points key exists in all WP summaries
        for wp in wps:
            assert "story_points" in wp
        # At least some WPs should have story points assigned
        wps_with_sp = [wp for wp in wps if wp.get("story_points") is not None]
        print(f"\n  WPs with story points: {len(wps_with_sp)}/{len(wps)}")
        for wp in wps_with_sp:
            print(f"    [{wp['id']}] {wp['subject']}: {wp['story_points']} SP")


# ---------------------------------------------------------------------------
# WP text search
# ---------------------------------------------------------------------------

class TestWPSearch:
    def test_search_by_subject(self, session, test_project):
        """Create a WP, search for it by subject text, verify found."""
        wp = wp_mod.create_work_package(
            session,
            project_ref=str(test_project["id"]),
            subject="Design Phase Alpha",
            schedule_manually=True,
        )
        assert wp["id"] > 0

        results = wp_mod.search_work_packages(
            session, "Alpha", project_ref=str(test_project["id"])
        )
        assert isinstance(results, list)
        assert len(results) >= 1
        found_ids = [r["id"] for r in results]
        assert wp["id"] in found_ids
        print(f"\n  Searched 'Alpha' in project {test_project['id']}: found {len(results)} WPs")

    def test_search_no_results(self, session, test_project):
        """Search for non-existent text returns empty list."""
        results = wp_mod.search_work_packages(
            session, "ZZZNonExistentText999", project_ref=str(test_project["id"])
        )
        assert isinstance(results, list)
        assert len(results) == 0

    def test_search_global(self, session):
        """Search across all projects (no project filter)."""
        results = wp_mod.search_work_packages(session, "Ontwerp")
        assert isinstance(results, list)
        # May or may not find results depending on data
        print(f"\n  Global search 'Ontwerp': found {len(results)} WPs")


# ---------------------------------------------------------------------------
# Remaining hours on WP update
# ---------------------------------------------------------------------------

class TestRemainingHoursUpdate:
    def test_set_remaining_hours(self, session, test_project):
        """Create WP, set remaining hours, verify in summary."""
        wp = wp_mod.create_work_package(
            session,
            project_ref=str(test_project["id"]),
            subject="Task With Remaining",
            estimated_hours=8,
            schedule_manually=True,
        )
        assert wp["id"] > 0

        updated = wp_mod.update_work_package(
            session, wp["id"], remaining_hours=4.0
        )
        assert updated["remaining_hours"] == 4.0
        print(f"\n  WP {wp['id']}: remaining_hours={updated['remaining_hours']}")

    def test_set_remaining_hours_zero(self, session, test_project):
        """Set remaining hours to 0."""
        wp = wp_mod.create_work_package(
            session,
            project_ref=str(test_project["id"]),
            subject="Task Zero Remaining",
            estimated_hours=8,
            schedule_manually=True,
        )
        updated = wp_mod.update_work_package(
            session, wp["id"], remaining_hours=0
        )
        assert updated["remaining_hours"] == 0.0
        print(f"\n  WP {wp['id']}: remaining_hours={updated['remaining_hours']}")


# ---------------------------------------------------------------------------
# Non-working days / Calendar
# ---------------------------------------------------------------------------

class TestCalendar:
    def test_list_non_working_days(self, session):
        """List non-working days — may be empty, that's fine."""
        result = cal_mod.list_non_working_days(session)
        assert isinstance(result, list)
        for d in result:
            assert "date" in d
            assert "name" in d
        print(f"\n  Non-working days: {len(result)}")
        for d in result[:5]:
            print(f"    {d['date']}: {d['name']}")

    def test_list_non_working_days_by_year(self, session):
        """List non-working days filtered by year."""
        result = cal_mod.list_non_working_days(session, year=2026)
        assert isinstance(result, list)
        for d in result:
            assert d["date"] is None or d["date"].startswith("2026")
        print(f"\n  Non-working days in 2026: {len(result)}")

    def test_working_days_calculation(self, session):
        """Calculate working days for a known range."""
        result = cal_mod.get_working_days_between(
            session, "2026-03-23", "2026-03-27"
        )
        assert isinstance(result, dict)
        assert result["start_date"] == "2026-03-23"
        assert result["end_date"] == "2026-03-27"
        assert result["total_days"] == 5
        # Mon-Fri = 5 working days (unless there's a holiday)
        assert result["working_days"] >= 3  # At minimum, even with holidays
        assert result["working_days"] <= 5
        assert result["weekends_excluded"] == 0  # Mon-Fri has no weekends
        print(f"\n  Working days 2026-03-23 to 2026-03-27: {result['working_days']}")

    def test_working_days_with_weekend(self, session):
        """Calculate working days over a period including weekends."""
        result = cal_mod.get_working_days_between(
            session, "2026-03-23", "2026-03-29"
        )
        assert isinstance(result, dict)
        assert result["total_days"] == 7
        assert result["weekends_excluded"] == 2  # Sat + Sun
        assert result["working_days"] <= 5
        print(f"\n  Working days 2026-03-23 to 2026-03-29: {result['working_days']} (weekends: {result['weekends_excluded']})")

    def test_working_days_reversed_dates(self, session):
        """End before start returns 0."""
        result = cal_mod.get_working_days_between(
            session, "2026-03-27", "2026-03-23"
        )
        assert result["working_days"] == 0
        assert result["total_days"] == 0


# ---------------------------------------------------------------------------
# Plan import (batch create from JSON)
# ---------------------------------------------------------------------------

class TestPlanImport:
    def test_import_plan_from_file(self, session, test_project, tmp_dir):
        """Import a plan JSON with 3 WPs and 2 relations, verify created."""
        plan_data = {
            "work_packages": [
                {
                    "ref": "design",
                    "subject": "Design Phase",
                    "type": "Task",
                    "estimated_hours": 40,
                    "start_date": "2026-04-01",
                    "due_date": "2026-04-12",
                    "parent_ref": None,
                    "schedule_manually": True,
                },
                {
                    "ref": "build",
                    "subject": "Build Phase",
                    "type": "Task",
                    "estimated_hours": 80,
                    "parent_ref": None,
                    "schedule_manually": True,
                },
                {
                    "ref": "test",
                    "subject": "Test Phase",
                    "type": "Task",
                    "estimated_hours": 24,
                    "parent_ref": None,
                    "schedule_manually": True,
                },
            ],
            "relations": [
                {"from_ref": "build", "to_ref": "design", "type": "follows", "lag": 0},
                {"from_ref": "test", "to_ref": "build", "type": "follows", "lag": 0},
            ],
        }

        # Write plan to temp file
        plan_file = os.path.join(tmp_dir, "test_plan.json")
        with open(plan_file, "w") as f:
            json.dump(plan_data, f)

        result = import_plan_mod.import_plan_from_file(
            session, str(test_project["id"]), plan_file
        )
        assert result["created_work_packages"] == 3
        assert result["created_relations"] == 2
        assert len(result["ref_map"]) == 3
        assert "design" in result["ref_map"]
        assert "build" in result["ref_map"]
        assert "test" in result["ref_map"]
        print(f"\n  Imported plan: {result['created_work_packages']} WPs, {result['created_relations']} rels")
        print(f"    ref_map: {result['ref_map']}")

        # Verify WPs exist
        wps = wp_mod.list_work_packages(session, project_ref=str(test_project["id"]))
        wp_subjects = {wp["subject"] for wp in wps}
        assert "Design Phase" in wp_subjects
        assert "Build Phase" in wp_subjects
        assert "Test Phase" in wp_subjects

        # Verify relations exist
        build_id = result["ref_map"]["build"]
        build_wp = wp_mod.get_work_package(session, build_id)
        rel_types = [r["type"] for r in build_wp.get("relations", [])]
        assert "follows" in rel_types or "precedes" in rel_types
        print(f"    Build WP relations: {build_wp.get('relations', [])}")

    def test_import_plan_with_hierarchy(self, session, test_project, tmp_dir):
        """Import plan with parent/child WPs."""
        plan_data = {
            "work_packages": [
                {
                    "ref": "parent",
                    "subject": "Parent Task Import",
                    "type": "Task",
                    "parent_ref": None,
                    "schedule_manually": True,
                },
                {
                    "ref": "child1",
                    "subject": "Child 1 Import",
                    "type": "Task",
                    "parent_ref": "parent",
                    "schedule_manually": True,
                },
                {
                    "ref": "child2",
                    "subject": "Child 2 Import",
                    "type": "Task",
                    "parent_ref": "parent",
                    "schedule_manually": True,
                },
            ],
            "relations": [],
        }

        plan_file = os.path.join(tmp_dir, "test_plan_hierarchy.json")
        with open(plan_file, "w") as f:
            json.dump(plan_data, f)

        result = import_plan_mod.import_plan_from_file(
            session, str(test_project["id"]), plan_file
        )
        assert result["created_work_packages"] == 3

        # Verify hierarchy
        parent_id = result["ref_map"]["parent"]
        child1_id = result["ref_map"]["child1"]
        child2_id = result["ref_map"]["child2"]

        child1_wp = wp_mod.get_work_package(session, child1_id)
        child2_wp = wp_mod.get_work_package(session, child2_id)
        assert child1_wp["parent_id"] == parent_id
        assert child2_wp["parent_id"] == parent_id
        print(f"\n  Imported hierarchy: parent={parent_id}, child1={child1_id}, child2={child2_id}")

    def test_import_file_not_found(self, session, test_project):
        """Import non-existent file raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            import_plan_mod.import_plan_from_file(
                session, str(test_project["id"]),
                "/nonexistent/path/plan.json",
            )


# ---------------------------------------------------------------------------
# Pagination support
# ---------------------------------------------------------------------------

class TestPagination:
    def test_list_all_work_packages_global(self, session):
        """List all WPs globally; should succeed even with many WPs."""
        wps = wp_mod.list_work_packages(session)
        assert isinstance(wps, list)
        assert len(wps) > 0
        print(f"\n  Global WP list (paginated): {len(wps)} work packages")

    def test_list_work_packages_project(self, session, test_project):
        """Create several WPs and list them; verify pagination works."""
        # Create 3 WPs
        for i in range(3):
            wp_mod.create_work_package(
                session,
                project_ref=str(test_project["id"]),
                subject=f"Pagination Test {i}",
                schedule_manually=True,
            )
        wps = wp_mod.list_work_packages(
            session, project_ref=str(test_project["id"])
        )
        assert len(wps) >= 3
        print(f"\n  Project WPs (paginated): {len(wps)}")

    def test_list_users_paginated(self, session):
        """List all users — should work without error."""
        users = session.api.list_users()
        assert isinstance(users, list)
        assert len(users) > 0
        print(f"\n  Users (paginated): {len(users)}")

    def test_list_relations_paginated(self, session):
        """List all relations — should work without error."""
        rels = session.api.list_relations()
        assert isinstance(rels, list)
        print(f"\n  Relations (paginated): {len(rels)}")


# ---------------------------------------------------------------------------
# Project copy
# ---------------------------------------------------------------------------

class TestProjectCopy:
    def test_copy_project_with_wps_and_relations(self, session):
        """Create a project with 2 WPs and 1 relation, copy it, verify."""
        uid = str(int(time.time() * 1000))[-8:]
        # Create source project
        source = proj_mod.create_project(
            session,
            name=f"Copy Source {uid}",
            identifier=f"copy-src-{uid}",
        )
        new_proj = None
        try:
            # Create 2 WPs
            wp1 = wp_mod.create_work_package(
                session, str(source["id"]),
                "WP Alpha", estimated_hours=8,
                start_date="2026-05-01", due_date="2026-05-05",
                schedule_manually=True,
            )
            wp2 = wp_mod.create_work_package(
                session, str(source["id"]),
                "WP Beta", estimated_hours=16,
                schedule_manually=True,
            )

            # Create relation: wp2 follows wp1
            rel_mod.add_relation(
                session,
                from_id=wp2["id"],
                to_id=wp1["id"],
                relation_type="follows",
            )

            # Copy
            result = proj_mod.copy_project(
                session,
                str(source["id"]),
                f"Copy Target {uid}",
                f"copy-tgt-{uid}",
            )
            new_proj = result["new_project"]
            assert result["copied_work_packages"] == 2
            assert result["copied_relations"] >= 1
            print(f"\n  Copied project: {result['source_project']} -> {new_proj['name']}")
            print(f"    WPs: {result['copied_work_packages']}, Relations: {result['copied_relations']}")

            # Verify new project has WPs
            new_wps = wp_mod.list_work_packages(
                session, project_ref=str(new_proj["id"])
            )
            assert len(new_wps) == 2
            new_subjects = {wp["subject"] for wp in new_wps}
            assert "WP Alpha" in new_subjects
            assert "WP Beta" in new_subjects

            # Verify new project has relations
            new_wp_ids = {wp["id"] for wp in new_wps}
            all_rels = rel_mod.list_relations(session)
            project_rels = [
                r for r in all_rels
                if r.get("from_id") in new_wp_ids or r.get("to_id") in new_wp_ids
            ]
            assert len(project_rels) >= 1
            print(f"    New project relations: {len(project_rels)}")

        finally:
            # Cleanup both projects
            try:
                if new_proj:
                    proj_mod.delete_project(session, str(new_proj["id"]))
            except OpenProjectError:
                pass
            try:
                proj_mod.delete_project(session, str(source["id"]))
            except OpenProjectError:
                pass


# ---------------------------------------------------------------------------
# Lookup commands
# ---------------------------------------------------------------------------

class TestLookupCommands:
    def test_list_statuses(self, session):
        """List statuses with id, name, isClosed."""
        statuses = session.get_statuses()
        assert len(statuses) > 0
        names = [s["name"] for s in statuses]
        assert "New" in names
        assert "Closed" in names
        print(f"\n  Statuses: {len(statuses)}")

    def test_list_types(self, session):
        """List types with id, name, isMilestone."""
        types = session.get_types()
        assert len(types) > 0
        names = [t["name"] for t in types]
        assert "Task" in names
        assert "Milestone" in names
        print(f"\n  Types: {len(types)}")

    def test_list_priorities(self, session):
        """List priorities with id, name."""
        priorities = session.get_priorities()
        assert len(priorities) > 0
        names = [p["name"] for p in priorities]
        assert "Normal" in names
        print(f"\n  Priorities: {len(priorities)}")

    def test_list_roles(self, session):
        """List roles with id, name."""
        roles = session.get_roles()
        assert len(roles) > 0
        assert any(r["name"] for r in roles)
        print(f"\n  Roles: {len(roles)}")
