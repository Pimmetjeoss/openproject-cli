#!/usr/bin/env python3
"""OpenProject CLI — A stateful command-line interface for OpenProject.

Wraps the OpenProject REST API v3 (HAL+JSON) for use by AI agents
and power users. Focused on planning capabilities:
- Personnel planning (users as workers, task assignment)
- Project planning (tasks, dependencies, auto-scheduling, critical path)
- Machine planning (machines as users with prefix 'machine.')

Usage:
    # One-shot commands
    cli-anything-openproject project list
    cli-anything-openproject wp create --project prod-upgrade --subject "Design"
    cli-anything-openproject plan critical-path --project prod-upgrade

    # Interactive REPL (default when no subcommand given)
    cli-anything-openproject
"""

from __future__ import annotations

import json
import shlex
import sys
from typing import Any, Optional

import click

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
    sprint as sprint_mod,
    analysis as analysis_mod,
    calendar as cal_mod,
    import_plan as import_plan_mod,
)
from cli_anything.openproject.core.session import Session
from cli_anything.openproject.utils.openproject_backend import (
    DEFAULT_BASE_URL,
    DEFAULT_API_KEY,
    OpenProjectError,
    OpenProjectConnectionError,
    OpenProjectNotFoundError,
    OpenProjectAuthError,
    OpenProjectValidationError,
)
from cli_anything.openproject.utils.repl_skin import ReplSkin


# ---------------------------------------------------------------------------
# Global state
# ---------------------------------------------------------------------------

_session: Optional[Session] = None
_json_output: bool = False
_repl_mode: bool = False
_skin = ReplSkin("openproject", version="1.0.0")


def get_session() -> Session:
    global _session
    if _session is None:
        _session = Session()
    return _session


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def output(data: Any, message: str = "") -> None:
    if _json_output:
        click.echo(json.dumps(data, indent=2, default=str))
        return
    if message:
        if _repl_mode:
            _skin.success(message)
        else:
            click.echo(message)
    if isinstance(data, list):
        _print_list(data)
    elif isinstance(data, dict):
        _print_dict(data)
    else:
        click.echo(str(data))


def _print_list(items: list) -> None:
    if not items:
        click.echo("  (empty)")
        return
    if isinstance(items[0], dict):
        headers = list(items[0].keys())
        # Limit columns for readability
        display_keys = [k for k in headers if not k.endswith("_at") and k != "schedule_manually"][:8]
        if _repl_mode:
            rows = [[str(item.get(k, ""))[:40] for k in display_keys] for item in items]
            _skin.table(display_keys, rows)
        else:
            fmt = "  ".join(f"{{:<{max(len(k), 10)}}}" for k in display_keys)
            click.echo(fmt.format(*display_keys))
            click.echo("-" * (sum(max(len(k), 10) + 2 for k in display_keys)))
            for item in items:
                vals = [str(item.get(k, ""))[:40] for k in display_keys]
                click.echo(fmt.format(*vals))
    else:
        for item in items:
            click.echo(f"  - {item}")


def _print_dict(data: dict) -> None:
    for key, value in data.items():
        if isinstance(value, list):
            click.echo(f"  {key}:")
            for item in value:
                if isinstance(item, dict):
                    summary = ", ".join(f"{k}={v}" for k, v in list(item.items())[:4])
                    click.echo(f"    - {summary}")
                else:
                    click.echo(f"    - {item}")
        elif isinstance(value, dict):
            summary = ", ".join(f"{k}={v}" for k, v in list(value.items())[:4])
            click.echo(f"  {key}: {summary}")
        else:
            if _repl_mode:
                _skin.status(key, str(value) if value is not None else "-")
            else:
                click.echo(f"  {key}: {value}")


def _handle_error(e: Exception) -> None:
    msg = str(e)
    if _json_output:
        click.echo(json.dumps({"error": msg}))
    elif _repl_mode:
        _skin.error(msg)
    else:
        click.echo(f"Error: {msg}", err=True)
    if not _repl_mode:
        sys.exit(1)


# ---------------------------------------------------------------------------
# Main CLI group
# ---------------------------------------------------------------------------

@click.group(invoke_without_command=True)
@click.option("--json", "json_flag", is_flag=True, help="Output in JSON format")
@click.option("--url", default=None, help="OpenProject base URL")
@click.option("--api-key", default=None, help="API key for authentication")
@click.pass_context
def cli(ctx: click.Context, json_flag: bool, url: str | None, api_key: str | None) -> None:
    """OpenProject CLI — Project planning from the command line."""
    global _json_output, _session
    _json_output = json_flag

    if url or api_key:
        _session = Session(
            base_url=url or DEFAULT_BASE_URL,
            api_key=api_key or DEFAULT_API_KEY,
        )

    if ctx.invoked_subcommand is None:
        ctx.invoke(repl)


# ---------------------------------------------------------------------------
# PROJECT commands
# ---------------------------------------------------------------------------

@cli.group()
def project():
    """Manage projects."""


@project.command("list")
def project_list():
    """List all projects."""
    try:
        result = proj_mod.list_projects(get_session())
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@project.command("show")
@click.argument("project_ref")
def project_show(project_ref: str):
    """Show project details."""
    try:
        result = proj_mod.get_project(get_session(), project_ref)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@project.command("create")
@click.option("--name", "-n", required=True, help="Project name")
@click.option("--identifier", "-i", default=None, help="URL-safe identifier")
@click.option("--description", "-d", default="", help="Description")
@click.option("--public", is_flag=True, help="Make project public")
@click.option("--parent", default=None, type=int, help="Parent project ID")
def project_create(name: str, identifier: str | None, description: str, public: bool, parent: int | None):
    """Create a new project."""
    try:
        result = proj_mod.create_project(
            get_session(), name, identifier, description, public, parent
        )
        output(result, f"Project '{name}' created (ID: {result['id']})")
    except OpenProjectError as e:
        _handle_error(e)


@project.command("update")
@click.argument("project_ref")
@click.option("--name", "-n", default=None, help="New name")
@click.option("--description", "-d", default=None, help="New description")
@click.option("--public/--private", default=None, help="Public/private")
def project_update(project_ref: str, name: str | None, description: str | None, public: bool | None):
    """Update a project."""
    try:
        result = proj_mod.update_project(
            get_session(), project_ref, name=name, description=description, public=public
        )
        output(result, f"Project '{project_ref}' updated")
    except OpenProjectError as e:
        _handle_error(e)


@project.command("delete")
@click.argument("project_ref")
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation")
def project_delete(project_ref: str, yes: bool):
    """Delete a project."""
    if not yes and not _json_output:
        click.confirm(f"Delete project '{project_ref}'?", abort=True)
    try:
        result = proj_mod.delete_project(get_session(), project_ref)
        output(result, "Project deleted")
    except OpenProjectError as e:
        _handle_error(e)


@project.command("copy")
@click.argument("source_ref")
@click.option("--name", "-n", required=True, help="New project name")
@click.option("--identifier", "-i", default=None, help="New project identifier")
def project_copy(source_ref: str, name: str, identifier: str | None):
    """Copy a project including work packages and relations."""
    try:
        result = proj_mod.copy_project(
            get_session(), source_ref, name, identifier
        )
        new_proj = result["new_project"]
        msg = (
            f"Copied '{result['source_project']}' -> '{new_proj['name']}' "
            f"(ID: {new_proj['id']}, {result['copied_work_packages']} WPs, "
            f"{result['copied_relations']} relations)"
        )
        output(result, msg)
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# WORK PACKAGE commands
# ---------------------------------------------------------------------------

@cli.group()
def wp():
    """Manage work packages (tasks)."""


@wp.command("list")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
@click.option("--status", "-s", default=None, help="Filter by status name")
@click.option("--assignee", "-a", default=None, help="Filter by assignee ID")
@click.option("--type", "-t", "wp_type", default=None, help="Filter by type name")
def wp_list(project: str | None, status: str | None, assignee: str | None, wp_type: str | None):
    """List work packages."""
    try:
        result = wp_mod.list_work_packages(
            get_session(), project, status, assignee, wp_type
        )
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@wp.command("show")
@click.argument("wp_id", type=int)
def wp_show(wp_id: int):
    """Show work package details with relations."""
    try:
        result = wp_mod.get_work_package(get_session(), wp_id)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@wp.command("create")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
@click.option("--subject", "-s", required=True, help="Work package title")
@click.option("--type", "-t", "wp_type", default="Task", help="Type (Task, Milestone, etc.)")
@click.option("--assignee", "-a", default=None, type=int, help="Assignee user ID")
@click.option("--estimate", "-e", default=None, type=float, help="Estimated hours")
@click.option("--start", default=None, help="Start date (YYYY-MM-DD)")
@click.option("--due", default=None, help="Due date (YYYY-MM-DD)")
@click.option("--parent", default=None, type=int, help="Parent WP ID")
@click.option("--manual-schedule", is_flag=True, help="Schedule manually (skip auto-scheduling)")
@click.option("--priority", default=None, help="Priority (Low, Normal, High, Immediate)")
@click.option("--description", "-d", default="", help="Description")
@click.option("--status", default=None, help="Initial status")
@click.option("--percent", default=None, type=int, help="Percentage done (0-100)")
@click.option("--version", "version_id", default=None, type=int, help="Version/sprint ID")
@click.option("--responsible", default=None, type=int, help="Responsible user ID")
@click.option("--story-points", "story_points", default=None, type=int, help="Story points")
def wp_create(
    project: str, subject: str, wp_type: str, assignee: int | None,
    estimate: float | None, start: str | None, due: str | None,
    parent: int | None, manual_schedule: bool, priority: str | None,
    description: str, status: str | None, percent: int | None,
    version_id: int | None, responsible: int | None,
    story_points: int | None,
):
    """Create a work package."""
    try:
        result = wp_mod.create_work_package(
            get_session(), project, subject,
            wp_type=wp_type, assignee_id=assignee,
            estimated_hours=estimate, start_date=start, due_date=due,
            parent_id=parent, schedule_manually=manual_schedule,
            priority=priority, description=description,
            status=status, percentage_done=percent,
            version_id=version_id, responsible_id=responsible,
            story_points=story_points,
        )
        output(result, f"Work package '{subject}' created (ID: {result['id']})")
    except (OpenProjectError, ValueError) as e:
        _handle_error(e)


@wp.command("update")
@click.argument("wp_id", type=int)
@click.option("--subject", "-s", default=None, help="New subject")
@click.option("--status", default=None, help="New status")
@click.option("--assignee", "-a", default=None, type=int, help="New assignee (0 to unassign)")
@click.option("--estimate", "-e", default=None, type=float, help="Estimated hours")
@click.option("--remaining", default=None, type=float, help="Remaining hours")
@click.option("--start", default=None, help="Start date (YYYY-MM-DD)")
@click.option("--due", default=None, help="Due date (YYYY-MM-DD)")
@click.option("--percent", default=None, type=int, help="Percentage done (0-100)")
@click.option("--priority", default=None, help="Priority")
@click.option("--description", "-d", default=None, help="Description")
@click.option("--parent", default=None, type=int, help="Parent WP ID (0 to remove)")
@click.option("--manual-schedule/--auto-schedule", default=None, help="Scheduling mode")
@click.option("--version", "version_id", default=None, type=int, help="Version/sprint ID (0 to unassign)")
@click.option("--responsible", default=None, type=int, help="Responsible user ID (0 to unassign)")
@click.option("--story-points", "story_points", default=None, type=int, help="Story points")
def wp_update(
    wp_id: int, subject: str | None, status: str | None,
    assignee: int | None, estimate: float | None,
    remaining: float | None,
    start: str | None, due: str | None, percent: int | None,
    priority: str | None, description: str | None,
    parent: int | None, manual_schedule: bool | None,
    version_id: int | None, responsible: int | None,
    story_points: int | None,
):
    """Update a work package."""
    try:
        result = wp_mod.update_work_package(
            get_session(), wp_id,
            subject=subject, status=status, assignee_id=assignee,
            estimated_hours=estimate, remaining_hours=remaining,
            start_date=start, due_date=due,
            percentage_done=percent, priority=priority,
            description=description, parent_id=parent,
            schedule_manually=manual_schedule,
            version_id=version_id, responsible_id=responsible,
            story_points=story_points,
        )
        output(result, f"Work package {wp_id} updated")
    except (OpenProjectError, ValueError) as e:
        _handle_error(e)


@wp.command("delete")
@click.argument("wp_id", type=int)
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation")
def wp_delete(wp_id: int, yes: bool):
    """Delete a work package."""
    if not yes and not _json_output:
        click.confirm(f"Delete work package {wp_id}?", abort=True)
    try:
        result = wp_mod.delete_work_package(get_session(), wp_id)
        output(result, f"Work package {wp_id} deleted")
    except OpenProjectError as e:
        _handle_error(e)


@wp.command("assign")
@click.argument("wp_id", type=int)
@click.option("--user", "-u", required=True, type=int, help="User ID to assign")
def wp_assign(wp_id: int, user: int):
    """Assign a user to a work package."""
    try:
        result = wp_mod.assign_work_package(get_session(), wp_id, user)
        output(result, f"User {user} assigned to WP {wp_id}")
    except OpenProjectError as e:
        _handle_error(e)


@wp.command("tree")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
def wp_tree(project: str | None):
    """Show work package hierarchy as a tree."""
    try:
        tree = wp_mod.build_tree(get_session(), project_ref=project)
        if _json_output:
            click.echo(json.dumps(tree, indent=2, default=str))
        else:
            _print_tree(tree, indent=0)
    except OpenProjectError as e:
        _handle_error(e)


@wp.command("search")
@click.argument("text")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
def wp_search(text: str, project: str | None):
    """Search work packages by subject text."""
    try:
        result = wp_mod.search_work_packages(get_session(), text, project_ref=project)
        output(result, f"Found {len(result)} work packages matching '{text}'")
    except OpenProjectError as e:
        _handle_error(e)


def _print_tree(nodes: list[dict], indent: int = 0) -> None:
    for node in nodes:
        prefix = "  " * indent + ("├─ " if indent > 0 else "")
        status = node.get("status", "")
        assignee = node.get("assignee", "")
        est = node.get("estimated_hours", 0)
        parts = [f"[{node['id']}] {node['subject']}"]
        if status:
            parts.append(f"({status})")
        if assignee:
            parts.append(f"-> {assignee}")
        if est:
            parts.append(f"{est}h")
        click.echo(prefix + " ".join(parts))
        children = node.get("children", [])
        if children:
            _print_tree(children, indent + 1)


# ---------------------------------------------------------------------------
# USER commands
# ---------------------------------------------------------------------------

@cli.group()
def user():
    """Manage users and machines."""


@user.command("list")
def user_list():
    """List all users."""
    try:
        result = user_mod.list_users(get_session())
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@user.command("show")
@click.argument("user_id", type=int)
def user_show(user_id: int):
    """Show user details."""
    try:
        result = user_mod.get_user(get_session(), user_id)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@user.command("create")
@click.option("--login", "-l", required=True, help="Login name")
@click.option("--first", "-f", required=True, help="First name")
@click.option("--last", required=True, help="Last name")
@click.option("--email", "-e", required=True, help="Email address")
@click.option("--password", "-p", default="ChangeMe123!", help="Password")
@click.option("--admin", is_flag=True, help="Grant admin rights")
def user_create(login: str, first: str, last: str, email: str, password: str, admin: bool):
    """Create a new user."""
    try:
        result = user_mod.create_user(
            get_session(), login, first, last, email, password, admin
        )
        output(result, f"User '{login}' created (ID: {result['id']})")
    except OpenProjectError as e:
        _handle_error(e)


@user.command("create-machine")
@click.option("--name", "-n", required=True, help="Machine name (e.g., 'cnc-1')")
@click.option("--email", "-e", default=None, help="Email (auto-generated if not provided)")
def user_create_machine(name: str, email: str | None):
    """Create a machine user (machine.<name>)."""
    try:
        result = user_mod.create_machine(get_session(), name, email)
        output(result, f"Machine '{result['login']}' created (ID: {result['id']})")
    except OpenProjectError as e:
        _handle_error(e)


@user.command("delete")
@click.argument("user_id", type=int)
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation")
def user_delete(user_id: int, yes: bool):
    """Delete a user."""
    if not yes and not _json_output:
        click.confirm(f"Delete user {user_id}?", abort=True)
    try:
        result = user_mod.delete_user(get_session(), user_id)
        output(result, f"User {user_id} deleted")
    except OpenProjectError as e:
        _handle_error(e)


@user.command("machines")
def user_machines():
    """List machine users only."""
    try:
        result = user_mod.list_machines(get_session())
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@user.command("workload")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
def user_workload(project: str | None):
    """Show assigned hours per user."""
    try:
        result = user_mod.get_user_workload(get_session(), project_ref=project)
        if _json_output:
            output(result)
        else:
            for entry in result:
                click.echo(
                    f"  {entry['user_name']} (ID: {entry['user_id']}): "
                    f"{entry['total_estimated_hours']:.1f}h estimated, "
                    f"{entry['total_remaining_hours']:.1f}h remaining, "
                    f"{entry['task_count']} tasks"
                )
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# RELATION commands
# ---------------------------------------------------------------------------

@cli.group()
def relation():
    """Manage relations (dependencies) between work packages."""


@relation.command("list")
@click.option("--wp", "wp_id", default=None, type=int, help="Filter by work package ID")
def relation_list(wp_id: int | None):
    """List relations."""
    try:
        result = rel_mod.list_relations(get_session(), wp_id=wp_id)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@relation.command("add")
@click.option("--from", "from_id", required=True, type=int, help="Source WP ID")
@click.option("--to", "to_id", required=True, type=int, help="Target WP ID")
@click.option("--type", "-t", "rel_type", default="follows", help="Relation type (follows, precedes, blocks, relates)")
@click.option("--lag", "-l", default=0, type=int, help="Lag in days")
@click.option("--description", "-d", default="", help="Description")
def relation_add(from_id: int, to_id: int, rel_type: str, lag: int, description: str):
    """Create a dependency between work packages."""
    try:
        result = rel_mod.add_relation(
            get_session(), from_id, to_id, rel_type, lag, description
        )
        output(result, f"Relation created: WP {from_id} {rel_type} WP {to_id}")
    except (OpenProjectError, ValueError) as e:
        _handle_error(e)


@relation.command("delete")
@click.argument("relation_id", type=int)
def relation_delete(relation_id: int):
    """Delete a relation."""
    try:
        result = rel_mod.delete_relation(get_session(), relation_id)
        output(result, f"Relation {relation_id} deleted")
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# MEMBERSHIP commands
# ---------------------------------------------------------------------------

@cli.group()
def membership():
    """Manage project memberships."""


@membership.command("list")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
def membership_list(project: str | None):
    """List project memberships."""
    try:
        result = mem_mod.list_memberships(get_session(), project_ref=project)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@membership.command("add")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
@click.option("--user", "-u", required=True, type=int, help="User ID")
@click.option("--role", "-r", default="Member", help="Role name or ID")
def membership_add(project: str, user: int, role: str):
    """Add a user to a project."""
    try:
        result = mem_mod.add_membership(get_session(), project, user, role)
        output(result, f"User {user} added to project '{project}' as {role}")
    except (OpenProjectError, ValueError) as e:
        _handle_error(e)


@membership.command("delete")
@click.argument("membership_id", type=int)
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation")
def membership_delete(membership_id: int, yes: bool):
    """Remove a membership."""
    if not yes and not _json_output:
        click.confirm(f"Delete membership {membership_id}?", abort=True)
    try:
        result = mem_mod.delete_membership(get_session(), membership_id)
        output(result, f"Membership {membership_id} deleted")
    except OpenProjectError as e:
        _handle_error(e)


@membership.command("update")
@click.argument("membership_id", type=int)
@click.option("--role", "-r", required=True, help="New role name or ID")
def membership_update(membership_id: int, role: str):
    """Update a membership's role."""
    try:
        result = mem_mod.update_membership(get_session(), membership_id, role)
        output(result, f"Membership {membership_id} updated")
    except (OpenProjectError, ValueError) as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# PLAN commands
# ---------------------------------------------------------------------------

@cli.group()
def plan():
    """Planning tools: Gantt, critical path, scheduling."""


@plan.command("gantt")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
@click.option("--width", "-w", default=60, type=int, help="Chart width in characters")
def plan_gantt(project: str | None, width: int):
    """Show ASCII Gantt chart."""
    try:
        if _json_output:
            wps = wp_mod.list_work_packages(get_session(), project_ref=project)
            output(wps)
        else:
            chart = plan_mod.generate_gantt(get_session(), project_ref=project, width=width)
            click.echo(chart)
    except OpenProjectError as e:
        _handle_error(e)


@plan.command("critical-path")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
def plan_critical_path(project: str | None):
    """Show the critical path through the project."""
    try:
        result = plan_mod.compute_critical_path(get_session(), project_ref=project)
        if _json_output:
            output(result)
        else:
            path = result.get("critical_path", [])
            if not path:
                click.echo("No critical path found (no dependencies).")
                return
            click.echo(f"Critical Path ({result['total_duration_days']:.0f} days, {result['total_estimated_hours']:.0f}h):")
            for i, wp in enumerate(path):
                arrow = " -> " if i < len(path) - 1 else ""
                click.echo(f"  [{wp['id']}] {wp['subject']} ({wp.get('start_date', '?')} - {wp.get('due_date', '?')}){arrow}")
    except OpenProjectError as e:
        _handle_error(e)


@plan.command("schedule")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
def plan_schedule(project: str | None):
    """Enable auto-scheduling on all work packages."""
    try:
        result = plan_mod.enable_auto_scheduling(get_session(), project_ref=project)
        if not result:
            output([], "All work packages already have auto-scheduling enabled.")
        else:
            output(result, f"Auto-scheduling enabled on {len(result)} work packages")
    except OpenProjectError as e:
        _handle_error(e)


@plan.command("workload")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
def plan_workload(project: str | None):
    """Show resource workload overview."""
    try:
        result = plan_mod.get_workload_overview(get_session(), project_ref=project)
        if _json_output:
            output(result)
        else:
            if not result:
                click.echo("No assigned work packages found.")
                return
            for entry in result:
                click.echo(
                    f"  {entry['user_name']} (ID: {entry['user_id']}): "
                    f"{entry['total_estimated_hours']:.1f}h estimated, "
                    f"{entry['total_remaining_hours']:.1f}h remaining, "
                    f"{entry['task_count']} tasks"
                )
                for task in entry.get("tasks", []):
                    click.echo(
                        f"    - [{task['wp_id']}] {task['subject']} "
                        f"({task['estimated_hours']:.1f}h, {task['status']})"
                    )
    except OpenProjectError as e:
        _handle_error(e)


@plan.command("dependencies")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
def plan_dependencies(project: str):
    """Analyze dependency graph: blocked tasks, chains, orphans."""
    try:
        result = analysis_mod.dependency_analysis(get_session(), project)
        if _json_output:
            output(result)
        else:
            click.echo(f"Dependency Analysis ({project}):")
            click.echo(f"  Tasks: {result['total_tasks']}, Relations: {result['total_relations']}")

            blocked = result.get("blocked_tasks", [])
            if blocked:
                click.echo(f"\n  Blocked Tasks ({len(blocked)}):")
                for bt in blocked:
                    blockers = ", ".join(
                        f"[{b['id']}] {b['subject']} ({b['status']})"
                        for b in bt["blocked_by"]
                    )
                    click.echo(f"    [{bt['id']}] {bt['subject']} — blocked by: {blockers}")
            else:
                click.echo("\n  No blocked tasks.")

            chains = result.get("blocking_chains", [])
            if chains:
                click.echo(f"\n  Blocking Chains:")
                for chain_info in chains:
                    chain = chain_info["chain"]
                    names = " -> ".join(c["subject"] for c in chain)
                    suffix = " (longest chain)" if chain_info is chains[0] else ""
                    click.echo(f"    {names} ({chain_info['length']} tasks{suffix})")
            else:
                click.echo("\n  No blocking chains.")

            orphans = result.get("orphaned_tasks", [])
            if orphans:
                click.echo(f"\n  Orphaned Tasks ({len(orphans)}):")
                for o in orphans:
                    click.echo(f"    [{o['id']}] {o['subject']} (no dependencies)")
            else:
                click.echo("\n  No orphaned tasks.")

            if result.get("has_cycles"):
                click.echo("\n  WARNING: Circular dependencies detected!")
            else:
                click.echo("\n  No circular dependencies detected.")

            click.echo(f"\n  Parallel paths: {result['parallel_paths']}")
    except OpenProjectError as e:
        _handle_error(e)


@plan.command("progress")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
def plan_progress(project: str):
    """Show project progress: planned vs actual, overdue tasks."""
    try:
        result = analysis_mod.progress_report(get_session(), project)
        if _json_output:
            output(result)
        else:
            comp = result["completion"]
            click.echo(f"Project Progress: {result['project']}")
            click.echo(
                f"\n  Tasks: {comp['tasks_done']}/{comp['tasks_total']} "
                f"completed ({comp['percentage']}%)"
            )
            if comp["hours_total"] > 0:
                hours_pct = round(comp["hours_done"] / comp["hours_total"] * 100)
                click.echo(
                    f"  Hours: {comp['hours_done']:.0f}/{comp['hours_total']:.0f}h "
                    f"completed ({hours_pct}%)"
                )

            click.echo("\n  By Status:")
            max_count = max(result["by_status"].values()) if result["by_status"] else 1
            for status_name, count in sorted(result["by_status"].items(), key=lambda x: -x[1]):
                bar_len = max(int(count / max_count * 20), 1) if max_count > 0 else 1
                bar = "\u2588" * bar_len
                click.echo(f"    {status_name:<16}{bar}  {count}")

            tl = result["timeline"]
            click.echo(f"\n  Timeline:")
            click.echo(f"    On schedule:  {tl['on_schedule']}")
            if tl["overdue"] > 0:
                click.echo(f"    Overdue:      {tl['overdue']}")
                for t in tl.get("overdue_tasks", []):
                    click.echo(f"      [{t['id']}] {t['subject']} (due {t['due_date']})")
            else:
                click.echo(f"    Overdue:      0")
            if tl["at_risk"] > 0:
                click.echo(f"    At risk:      {tl['at_risk']}")
                for t in tl.get("at_risk_tasks", []):
                    click.echo(
                        f"      [{t['id']}] {t['subject']} "
                        f"(due in {t['days_until_due']} days, {t['percentage_done']}% done)"
                    )
            else:
                click.echo(f"    At risk:      0")
    except OpenProjectError as e:
        _handle_error(e)


@plan.command("capacity")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
@click.option("--weeks", "-w", default=4, type=int, help="Number of weeks to plan")
def plan_capacity(project: str, weeks: int):
    """Show resource capacity utilization over N weeks."""
    try:
        result = analysis_mod.capacity_report(get_session(), project, weeks=weeks)
        if _json_output:
            output(result)
        else:
            click.echo(f"Capacity Report ({weeks} weeks from {result['start_date']}):")
            for user_entry in result["users"]:
                click.echo(f"\n  {user_entry['user_name']} ({HOURS_PER_WEEK}h/week):")
                for wi, week in enumerate(user_entry["weeks"]):
                    bar_len = min(int(week["utilization_pct"] / 100 * 20), 30)
                    bar = "\u2588" * bar_len
                    warn = " !!" if week["utilization_pct"] >= 100 else ""
                    click.echo(
                        f"    Week {wi + 1}:  {bar:<20}  "
                        f"{week['assigned_hours']:.0f}h/{week['available_hours']}h "
                        f"({week['utilization_pct']}%){warn}"
                    )

            overloaded = result["summary"].get("overloaded_users", [])
            if overloaded:
                names = ", ".join(
                    f"{o['user_name']} ({o['week_start']}: {o['utilization_pct']}%)"
                    for o in overloaded
                )
                click.echo(f"\n  Overloaded: {names}")
    except OpenProjectError as e:
        _handle_error(e)


HOURS_PER_WEEK = 40  # for display formatting


@plan.command("timeline")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
def plan_timeline(project: str):
    """Show project timeline with milestones and phases."""
    try:
        result = analysis_mod.timeline_view(get_session(), project)
        if _json_output:
            output(result)
        else:
            click.echo(f"Project Timeline:")

            milestones = result.get("milestones", [])
            if milestones:
                click.echo("\n  Milestones:")
                for m in milestones:
                    due = m.get("due_date") or "no date"
                    click.echo(f"    [{m['id']}] {m['subject']}  --- {due} ({m['status']})")
            else:
                click.echo("\n  No milestones.")

            phases = result.get("phases", [])
            if phases:
                click.echo("\n  Phases:")
                for p in phases:
                    start = p.get("start_date") or "?"
                    due = p.get("due_date") or "?"
                    children = p.get("children_count", 0)
                    pct = p.get("completion_pct", 0)
                    click.echo(
                        f"    [{p['id']}] {p['subject']}  "
                        f"{start} ======= {due} "
                        f"({p['status']}, {children} children, {pct}%)"
                    )
            else:
                click.echo("\n  No phases/epics.")
    except OpenProjectError as e:
        _handle_error(e)


@plan.command("sprint")
@click.argument("version_id", type=int)
def plan_sprint(version_id: int):
    """Show sprint summary with progress."""
    try:
        result = sprint_mod.sprint_summary(get_session(), version_id)
        if _json_output:
            output(result)
        else:
            v = result["version"]
            click.echo(f"Sprint: {v['name']} ({v['status']})")
            total_t = result["total_tasks"]
            done_t = result["completed_tasks"]
            click.echo(f"  Tasks: {done_t}/{total_t} completed")
            total_sp = result["total_story_points"]
            done_sp = result["completed_story_points"]
            pct = round(done_sp / total_sp * 100) if total_sp > 0 else 0
            click.echo(f"  Story Points: {done_sp}/{total_sp} completed ({pct}%)")
            est = result["total_estimated_hours"]
            click.echo(f"  Estimated: {est:.0f}h")
            click.echo("")
            click.echo("  Work Packages:")
            for wp in result["work_packages"]:
                parts = [f"[{wp['id']}] {wp['subject']}"]
                status_str = wp.get("status") or ""
                sp = wp.get("story_points")
                if sp is not None:
                    parts.append(f"({status_str}, {sp} SP)")
                elif status_str:
                    parts.append(f"({status_str})")
                click.echo(f"    " + " ".join(parts))
    except OpenProjectError as e:
        _handle_error(e)


@plan.command("burndown")
@click.argument("version_id", type=int)
def plan_burndown(version_id: int):
    """Show sprint burndown chart."""
    try:
        result = sprint_mod.sprint_burndown(get_session(), version_id)
        if _json_output:
            output(result)
        else:
            total = result["total_sp"]
            name = result["sprint_name"]
            remaining = result["remaining_sp"]
            click.echo(f"{name} Burndown ({total} SP total)")

            burndown = result["burndown"]
            if not burndown:
                click.echo("  No date range available for burndown chart.")
                return

            # ASCII chart
            chart_height = min(total, 12) if total > 0 else 1
            chart_width = len(burndown)

            if total > 0 and chart_width > 0:
                for row in range(chart_height, -1, -1):
                    sp_val = total * row / chart_height
                    label = f"{sp_val:4.0f} |"
                    line = ""
                    for point in burndown:
                        ideal = point["ideal_sp"]
                        actual = point["remaining_sp"]
                        ideal_row = round(ideal / total * chart_height) if total > 0 else 0
                        char = " "
                        if ideal_row == row:
                            char = "*"
                        if actual is not None:
                            actual_row = round(actual / total * chart_height) if total > 0 else 0
                            if actual_row == row:
                                char = "." if char == " " else char
                        line += char
                    click.echo(f"  {label}{line}")
                # X axis
                axis = "     |" + "_" * chart_width
                click.echo(f"  {axis}")
                day_labels = "      "
                step = max(chart_width // 7, 1)
                for i in range(chart_width):
                    if i % step == 0:
                        day_labels += str(i + 1).ljust(step)
                click.echo(f"  {day_labels}")
            click.echo(f"\n  * = ideal    . = actual remaining ({remaining} SP remaining)")
    except OpenProjectError as e:
        _handle_error(e)


@plan.command("velocity")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
def plan_velocity(project: str):
    """Show sprint velocity across sprints."""
    try:
        result = sprint_mod.velocity(get_session(), project)
        if _json_output:
            output(result)
        else:
            if not result:
                click.echo("No sprints found.")
                return
            click.echo("Sprint Velocity:")
            max_sp = max((r["total_sp"] for r in result), default=1) or 1
            bar_width = 20
            total_completed = 0
            sprint_count = 0
            for r in result:
                sp = r["completed_sp"]
                pct = r["completion_pct"]
                filled = round(sp / max_sp * bar_width) if max_sp > 0 else 0
                bar = "\u2588" * filled
                status_tag = f" [{r['status']}]" if r["status"] != "closed" else ""
                click.echo(
                    f"  {r['sprint']:20s} {bar:<{bar_width}s} {sp:>3d} SP ({pct:.0f}%){status_tag}"
                )
                total_completed += sp
                sprint_count += 1
            if sprint_count > 0:
                avg = total_completed / sprint_count
                click.echo(f"\n  Current avg: {avg:.0f} SP/sprint")
    except OpenProjectError as e:
        _handle_error(e)


@plan.command("sprint-board")
@click.argument("version_id", type=int)
def plan_sprint_board(version_id: int):
    """Show sprint board (WPs grouped by status)."""
    try:
        result = sprint_mod.sprint_board(get_session(), version_id)
        if _json_output:
            output(result)
        else:
            click.echo(f"{result['sprint']} Board:")
            columns = result["columns"]
            if not columns:
                click.echo("  (no work packages)")
                return

            # Build column headers and items
            col_names = list(columns.keys())
            col_items: list[list[str]] = []
            for name in col_names:
                items = []
                for wp in columns[name]:
                    sp = wp.get("story_points")
                    sp_str = f", {sp} SP" if sp is not None else ""
                    items.append(f"[{wp['id']}] {wp['subject'][:18]}{sp_str}")
                col_items.append(items)

            # Determine column width
            col_width = 24
            max_rows = max((len(items) for items in col_items), default=0)

            # Print headers
            headers = ""
            dividers = ""
            for name in col_names:
                count = len(columns[name])
                header = f"{name} ({count})"
                headers += header.ljust(col_width)
                dividers += ("\u2500" * min(len(header), col_width - 2)).ljust(col_width)
            click.echo(f"  {headers}")
            click.echo(f"  {dividers}")

            # Print rows
            for row_idx in range(max_rows):
                row = ""
                for items in col_items:
                    if row_idx < len(items):
                        row += items[row_idx][:col_width - 2].ljust(col_width)
                    else:
                        row += " " * col_width
                click.echo(f"  {row}")
    except OpenProjectError as e:
        _handle_error(e)


@plan.command("import")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
@click.option("--file", "-f", "file_path", required=True, help="JSON plan file")
def plan_import(project: str, file_path: str):
    """Import a project plan from a JSON file."""
    try:
        result = import_plan_mod.import_plan_from_file(
            get_session(), project, file_path
        )
        msg = (
            f"Imported {result['created_work_packages']} work packages "
            f"and {result['created_relations']} relations"
        )
        output(result, msg)
    except (OpenProjectError, FileNotFoundError) as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# EXPORT commands
# ---------------------------------------------------------------------------

@cli.group()
def export():
    """Export project data."""


@export.command("json")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
@click.option("--output", "-o", "output_path", default=None, help="Output file path")
def export_json_cmd(project: str, output_path: str | None):
    """Export full project as JSON."""
    try:
        result = export_mod.export_json(get_session(), project, output_path)
        output(result, f"Exported to {output_path}" if output_path else "")
    except OpenProjectError as e:
        _handle_error(e)


@export.command("csv")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
@click.option("--output", "-o", "output_path", default=None, help="Output file path")
def export_csv_cmd(project: str, output_path: str | None):
    """Export work packages as CSV."""
    try:
        result = export_mod.export_csv(get_session(), project, output_path)
        if isinstance(result, str):
            click.echo(result)
        else:
            output(result, f"Exported to {output_path}" if output_path else "")
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# VERSION commands
# ---------------------------------------------------------------------------

@cli.group()
def version():
    """Manage versions (sprints/milestones)."""


@version.command("list")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
def version_list(project: str | None):
    """List versions."""
    try:
        result = ver_mod.list_versions(get_session(), project_ref=project)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@version.command("show")
@click.argument("version_id", type=int)
def version_show(version_id: int):
    """Show version details."""
    try:
        result = ver_mod.get_version(get_session(), version_id)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@version.command("create")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
@click.option("--name", "-n", required=True, help="Version name")
@click.option("--description", "-d", default="", help="Description")
@click.option("--status", "-s", default="open", help="Status (open, closed, locked)")
@click.option("--start", default=None, help="Start date (YYYY-MM-DD)")
@click.option("--end", default=None, help="End date (YYYY-MM-DD)")
@click.option("--sharing", default="none", help="Sharing (none, descendants, hierarchy, tree, system)")
def version_create(project: str, name: str, description: str, status: str, start: str | None, end: str | None, sharing: str):
    """Create a version (sprint/milestone)."""
    try:
        result = ver_mod.create_version(
            get_session(), project, name, description, status, start, end, sharing
        )
        output(result, f"Version '{name}' created (ID: {result['id']})")
    except (OpenProjectError, ValueError) as e:
        _handle_error(e)


@version.command("update")
@click.argument("version_id", type=int)
@click.option("--name", "-n", default=None, help="New name")
@click.option("--description", "-d", default=None, help="New description")
@click.option("--status", "-s", default=None, help="Status (open, closed, locked)")
@click.option("--start", default=None, help="Start date (YYYY-MM-DD)")
@click.option("--end", default=None, help="End date (YYYY-MM-DD)")
@click.option("--sharing", default=None, help="Sharing mode")
def version_update(version_id: int, name: str | None, description: str | None, status: str | None, start: str | None, end: str | None, sharing: str | None):
    """Update a version."""
    try:
        result = ver_mod.update_version(
            get_session(), version_id, name=name, description=description,
            status=status, start_date=start, end_date=end, sharing=sharing,
        )
        output(result, f"Version {version_id} updated")
    except (OpenProjectError, ValueError) as e:
        _handle_error(e)


@version.command("delete")
@click.argument("version_id", type=int)
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation")
def version_delete(version_id: int, yes: bool):
    """Delete a version."""
    if not yes and not _json_output:
        click.confirm(f"Delete version {version_id}?", abort=True)
    try:
        result = ver_mod.delete_version(get_session(), version_id)
        output(result, f"Version {version_id} deleted")
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# TIME ENTRY commands
# ---------------------------------------------------------------------------

@cli.group("time")
def time_group():
    """Track time spent on work packages."""


@time_group.command("list")
@click.option("--wp", "wp_id", default=None, type=int, help="Filter by work package ID")
def time_list(wp_id: int | None):
    """List time entries."""
    try:
        result = time_mod.list_time_entries(get_session(), wp_id=wp_id)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@time_group.command("log")
@click.option("--wp", "wp_id", required=True, type=int, help="Work package ID")
@click.option("--hours", "-h", required=True, type=float, help="Hours spent")
@click.option("--date", "-d", required=True, help="Date (YYYY-MM-DD)")
@click.option("--comment", "-c", default="", help="Comment")
def time_log(wp_id: int, hours: float, date: str, comment: str):
    """Log time spent on a work package."""
    try:
        result = time_mod.log_time(
            get_session(), wp_id, hours, date, comment
        )
        output(result, f"Logged {hours}h on WP {wp_id}")
    except OpenProjectError as e:
        _handle_error(e)


@time_group.command("update")
@click.argument("time_entry_id", type=int)
@click.option("--hours", "-h", default=None, type=float, help="New hours")
@click.option("--date", "-d", default=None, help="New date (YYYY-MM-DD)")
@click.option("--comment", "-c", default=None, help="New comment")
def time_update(time_entry_id: int, hours: float | None, date: str | None, comment: str | None):
    """Update an existing time entry."""
    try:
        result = time_mod.update_time_entry(
            get_session(), time_entry_id,
            hours=hours, spent_on=date, comment=comment,
        )
        output(result, f"Time entry {time_entry_id} updated")
    except OpenProjectError as e:
        _handle_error(e)


@time_group.command("delete")
@click.argument("time_entry_id", type=int)
def time_delete(time_entry_id: int):
    """Delete a time entry."""
    try:
        result = time_mod.delete_time_entry(get_session(), time_entry_id)
        output(result, f"Time entry {time_entry_id} deleted")
    except OpenProjectError as e:
        _handle_error(e)


@time_group.command("summary")
@click.option("--wp", "wp_id", default=None, type=int, help="Filter by work package ID")
def time_summary(wp_id: int | None):
    """Show time entry summary (total, by user, by WP)."""
    try:
        result = time_mod.get_time_summary(get_session(), wp_id=wp_id)
        if _json_output:
            output(result)
        else:
            click.echo(f"  Total: {result['total_hours']:.1f}h ({result['total_entries']} entries)")
            if result["by_user"]:
                click.echo("  By user:")
                for u in result["by_user"]:
                    click.echo(f"    {u['user']}: {u['hours']:.1f}h")
            if result["by_wp"]:
                click.echo("  By work package:")
                for w in result["by_wp"]:
                    click.echo(f"    {w['work_package']}: {w['hours']:.1f}h")
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# ACTIVITY / COMMENT commands
# ---------------------------------------------------------------------------

@cli.group()
def activity():
    """View work package history and add comments."""


@activity.command("list")
@click.argument("wp_id", type=int)
def activity_list(wp_id: int):
    """List activities (changes + comments) for a work package."""
    try:
        result = act_mod.list_activities(get_session(), wp_id)
        if _json_output:
            output(result)
        else:
            for act in result:
                user = act.get("user_name") or "System"
                ts = act.get("created_at", "")[:19]
                comment = act.get("comment", "")
                changes = act.get("changes", [])
                click.echo(f"  [{act['id']}] {ts} by {user}")
                if comment:
                    click.echo(f"    Comment: {comment}")
                for change in changes:
                    click.echo(f"    - {change}")
    except OpenProjectError as e:
        _handle_error(e)


@activity.command("comment")
@click.argument("wp_id", type=int)
@click.option("--message", "-m", required=True, help="Comment text")
def activity_comment(wp_id: int, message: str):
    """Add a comment to a work package."""
    try:
        result = act_mod.add_comment(get_session(), wp_id, message)
        output(result, f"Comment added to WP {wp_id}")
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# CATEGORY commands
# ---------------------------------------------------------------------------

@cli.group()
def category():
    """Manage work package categories."""


@category.command("list")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
def category_list(project: str):
    """List categories for a project."""
    try:
        result = cat_mod.list_categories(get_session(), project)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@category.command("create")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
@click.option("--name", "-n", required=True, help="Category name")
def category_create(project: str, name: str):
    """Create a category in a project."""
    try:
        result = cat_mod.create_category(get_session(), project, name)
        output(result, f"Category '{name}' created")
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# WATCHER commands
# ---------------------------------------------------------------------------

@cli.group()
def watcher():
    """Manage work package watchers."""


@watcher.command("list")
@click.argument("wp_id", type=int)
def watcher_list(wp_id: int):
    """List watchers for a work package."""
    try:
        result = watch_mod.list_watchers(get_session(), wp_id)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@watcher.command("add")
@click.argument("wp_id", type=int)
@click.option("--user", "-u", required=True, type=int, help="User ID to add")
def watcher_add(wp_id: int, user: int):
    """Add a watcher to a work package."""
    try:
        result = watch_mod.add_watcher(get_session(), wp_id, user)
        output(result, f"User {user} added as watcher to WP {wp_id}")
    except OpenProjectError as e:
        _handle_error(e)


@watcher.command("remove")
@click.argument("wp_id", type=int)
@click.option("--user", "-u", required=True, type=int, help="User ID to remove")
def watcher_remove(wp_id: int, user: int):
    """Remove a watcher from a work package."""
    try:
        result = watch_mod.remove_watcher(get_session(), wp_id, user)
        output(result, f"User {user} removed as watcher from WP {wp_id}")
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# NOTIFICATION commands
# ---------------------------------------------------------------------------

@cli.group()
def notification():
    """Manage notifications."""


@notification.command("list")
def notification_list():
    """List notifications."""
    try:
        result = notif_mod.list_notifications(get_session())
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@notification.command("read")
@click.argument("notification_id", type=int)
def notification_read(notification_id: int):
    """Mark a notification as read."""
    try:
        result = notif_mod.mark_read(get_session(), notification_id)
        output(result, f"Notification {notification_id} marked as read")
    except OpenProjectError as e:
        _handle_error(e)


@notification.command("read-all")
def notification_read_all():
    """Mark all notifications as read."""
    try:
        result = notif_mod.mark_all_read(get_session())
        output(result, "All notifications marked as read")
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# MEETING commands
# ---------------------------------------------------------------------------

@cli.group()
def meeting():
    """Manage meetings."""


@meeting.command("list")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
def meeting_list(project: str | None):
    """List meetings."""
    try:
        result = meet_mod.list_meetings(get_session(), project_ref=project)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@meeting.command("show")
@click.argument("meeting_id", type=int)
def meeting_show(meeting_id: int):
    """Show meeting details."""
    try:
        result = meet_mod.get_meeting(get_session(), meeting_id)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@meeting.command("create")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
@click.option("--title", "-t", required=True, help="Meeting title")
@click.option("--start", "-s", required=True, help="Start time (ISO 8601, e.g. 2026-04-01T10:00:00Z)")
@click.option("--duration", "-d", default=1.0, type=float, help="Duration in hours")
@click.option("--location", "-l", default="", help="Location")
def meeting_create(project: str, title: str, start: str, duration: float, location: str):
    """Create a meeting."""
    try:
        result = meet_mod.create_meeting(
            get_session(), project, title, start, duration, location
        )
        output(result, f"Meeting '{title}' created (ID: {result['id']})")
    except OpenProjectError as e:
        _handle_error(e)


@meeting.command("delete")
@click.argument("meeting_id", type=int)
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation")
def meeting_delete(meeting_id: int, yes: bool):
    """Delete a meeting."""
    if not yes and not _json_output:
        click.confirm(f"Delete meeting {meeting_id}?", abort=True)
    try:
        result = meet_mod.delete_meeting(get_session(), meeting_id)
        output(result, f"Meeting {meeting_id} deleted")
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# NEWS commands
# ---------------------------------------------------------------------------

@cli.group()
def news():
    """Manage project news."""


@news.command("list")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
def news_list(project: str | None):
    """List news items."""
    try:
        result = news_mod.list_news(get_session(), project_ref=project)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@news.command("show")
@click.argument("news_id", type=int)
def news_show(news_id: int):
    """Show news item details."""
    try:
        result = news_mod.get_news(get_session(), news_id)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@news.command("create")
@click.option("--project", "-p", required=True, help="Project ID or identifier")
@click.option("--title", "-t", required=True, help="News title")
@click.option("--summary", "-s", default="", help="Short summary")
@click.option("--description", "-d", default="", help="Full description")
def news_create(project: str, title: str, summary: str, description: str):
    """Create a news item."""
    try:
        result = news_mod.create_news(
            get_session(), project, title, summary, description
        )
        output(result, f"News '{title}' created (ID: {result['id']})")
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# DOCUMENT commands
# ---------------------------------------------------------------------------

@cli.group()
def document():
    """Manage project documents."""


@document.command("list")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
def document_list(project: str | None):
    """List documents."""
    try:
        result = doc_mod.list_documents(get_session(), project_ref=project)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@document.command("show")
@click.argument("document_id", type=int)
def document_show(document_id: int):
    """Show document details."""
    try:
        result = doc_mod.get_document(get_session(), document_id)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# QUERY commands
# ---------------------------------------------------------------------------

@cli.group()
def query():
    """Manage saved queries (work package filters)."""


@query.command("list")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
def query_list(project: str | None):
    """List saved queries."""
    try:
        result = query_mod.list_queries(get_session(), project_ref=project)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@query.command("show")
@click.argument("query_id", type=int)
def query_show(query_id: int):
    """Show query details with filters and columns."""
    try:
        result = query_mod.get_query(get_session(), query_id)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@query.command("delete")
@click.argument("query_id", type=int)
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation")
def query_delete(query_id: int, yes: bool):
    """Delete a saved query."""
    if not yes and not _json_output:
        click.confirm(f"Delete query {query_id}?", abort=True)
    try:
        result = query_mod.delete_query(get_session(), query_id)
        output(result, f"Query {query_id} deleted")
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# BOARD commands
# ---------------------------------------------------------------------------

@cli.group()
def board():
    """View Kanban boards."""


@board.command("list")
@click.option("--project", "-p", default=None, help="Project ID or identifier")
def board_list(project: str | None):
    """List Kanban boards."""
    try:
        result = board_mod.list_boards(get_session(), project_ref=project)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@board.command("show")
@click.argument("board_id", type=int)
def board_show(board_id: int):
    """Show board details with columns/widgets."""
    try:
        result = board_mod.get_board(get_session(), board_id)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# ATTACHMENT commands
# ---------------------------------------------------------------------------

@cli.group()
def attachment():
    """Manage work package attachments."""


@attachment.command("list")
@click.argument("wp_id", type=int)
def attachment_list(wp_id: int):
    """List attachments on a work package."""
    try:
        result = attach_mod.list_attachments(get_session(), wp_id)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@attachment.command("show")
@click.argument("attachment_id", type=int)
def attachment_show(attachment_id: int):
    """Show attachment details."""
    try:
        result = attach_mod.get_attachment(get_session(), attachment_id)
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@attachment.command("upload")
@click.argument("wp_id", type=int)
@click.option("--file", "-f", "file_path", required=True, help="File path to upload")
@click.option("--description", "-d", default="", help="Description")
def attachment_upload(wp_id: int, file_path: str, description: str):
    """Upload a file to a work package."""
    try:
        result = attach_mod.upload_attachment(
            get_session(), wp_id, file_path, description
        )
        output(result, f"Uploaded '{result['file_name']}' to WP {wp_id}")
    except (OpenProjectError, FileNotFoundError) as e:
        _handle_error(e)


@attachment.command("download")
@click.argument("attachment_id", type=int)
@click.option("--output", "-o", "output_dir", default=".", help="Output directory")
def attachment_download(attachment_id: int, output_dir: str):
    """Download an attachment."""
    try:
        result = attach_mod.download_attachment(
            get_session(), attachment_id, output_dir
        )
        output(result, f"Downloaded to {result['output_path']}")
    except OpenProjectError as e:
        _handle_error(e)


@attachment.command("delete")
@click.argument("attachment_id", type=int)
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation")
def attachment_delete(attachment_id: int, yes: bool):
    """Delete an attachment."""
    if not yes and not _json_output:
        click.confirm(f"Delete attachment {attachment_id}?", abort=True)
    try:
        result = attach_mod.delete_attachment(get_session(), attachment_id)
        output(result, f"Attachment {attachment_id} deleted")
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# CALENDAR commands
# ---------------------------------------------------------------------------

@cli.group()
def calendar():
    """View working days and holidays."""


@calendar.command("holidays")
@click.option("--year", "-y", default=None, type=int, help="Filter by year")
def calendar_holidays(year: int | None):
    """List non-working days (holidays)."""
    try:
        result = cal_mod.list_non_working_days(get_session(), year=year)
        output(result, f"Found {len(result)} non-working days")
    except OpenProjectError as e:
        _handle_error(e)


@calendar.command("working-days")
@click.option("--start", required=True, help="Start date YYYY-MM-DD")
@click.option("--end", required=True, help="End date YYYY-MM-DD")
def calendar_working_days(start: str, end: str):
    """Count working days between two dates."""
    try:
        result = cal_mod.get_working_days_between(get_session(), start, end)
        output(result, f"{result['working_days']} working days between {start} and {end}")
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# INFO command
# ---------------------------------------------------------------------------

@cli.command("info")
def info():
    """Show OpenProject instance info and connection status."""
    try:
        s = get_session()
        root = s.api.ping()
        data = {
            "instance_name": root.get("instanceName"),
            "core_version": root.get("coreVersion"),
            "base_url": s.base_url,
            "session_id": s.session_id,
        }

        types = s.get_types()
        statuses = s.get_statuses()
        priorities = s.get_priorities()

        data["types"] = [t["name"] for t in types]
        data["statuses"] = [st["name"] for st in statuses]
        data["priorities"] = [p["name"] for p in priorities]

        output(data, "Connected to OpenProject")
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# LOOKUP commands (status, type, priority, role)
# ---------------------------------------------------------------------------

@cli.group()
def lookup():
    """List valid values for statuses, types, priorities, roles."""


@lookup.command("statuses")
def lookup_statuses():
    """List all work package statuses."""
    try:
        s = get_session()
        statuses = s.get_statuses()
        result = [{"id": st["id"], "name": st["name"], "is_closed": st.get("isClosed", False)} for st in statuses]
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@lookup.command("types")
def lookup_types():
    """List all work package types."""
    try:
        s = get_session()
        types = s.get_types()
        result = [{"id": t["id"], "name": t["name"], "color": t.get("color"), "is_milestone": t.get("isMilestone", False)} for t in types]
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@lookup.command("priorities")
def lookup_priorities():
    """List all priority levels."""
    try:
        s = get_session()
        priorities = s.get_priorities()
        result = [{"id": p["id"], "name": p["name"], "position": p.get("position"), "is_default": p.get("isDefault", False)} for p in priorities]
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


@lookup.command("roles")
def lookup_roles():
    """List all available roles."""
    try:
        s = get_session()
        roles = s.get_roles()
        result = [{"id": r["id"], "name": r["name"]} for r in roles]
        output(result)
    except OpenProjectError as e:
        _handle_error(e)


# ---------------------------------------------------------------------------
# REPL
# ---------------------------------------------------------------------------

@cli.command("repl", hidden=True)
def repl():
    """Start interactive REPL mode."""
    global _repl_mode
    _repl_mode = True

    # Test connection
    try:
        s = get_session()
        root = s.api.ping()
        _skin.print_banner()
        _skin.info(f"Connected to {root.get('instanceName', 'OpenProject')} v{root.get('coreVersion', '?')}")
        _skin.info(f"API: {s.base_url}")
    except OpenProjectError as e:
        _skin.print_banner()
        _skin.error(f"Cannot connect: {e}")

    commands = {
        "project": "Manage projects (list, show, create, update, delete, copy)",
        "wp": "Manage work packages (list, show, create, update, delete, assign, tree, search)",
        "user": "Manage users (list, show, create, create-machine, delete, machines, workload)",
        "relation": "Manage relations (list, add, delete)",
        "membership": "Manage memberships (list, add, update, delete)",
        "version": "Manage versions/sprints (list, show, create, update, delete)",
        "time": "Track time entries (list, log, update, delete, summary)",
        "activity": "View WP history and comments (list, comment)",
        "category": "Manage categories (list, create)",
        "watcher": "Manage WP watchers (list, add, remove)",
        "notification": "Manage notifications (list, read, read-all)",
        "meeting": "Manage meetings (list, show, create, delete)",
        "news": "Manage project news (list, show, create)",
        "document": "View project documents (list, show)",
        "query": "Manage saved queries (list, show, delete)",
        "board": "View Kanban boards (list, show)",
        "attachment": "Manage WP attachments (list, show, upload, download, delete)",
        "plan": "Planning tools (gantt, critical-path, schedule, workload, dependencies, progress, capacity, timeline, sprint, burndown, velocity, sprint-board, import)",
        "calendar": "View working days and holidays (holidays, working-days)",
        "export": "Export data (json, csv)",
        "lookup": "List valid values (statuses, types, priorities, roles)",
        "info": "Show instance info",
        "help": "Show this help",
        "quit": "Exit the REPL",
    }

    try:
        pt_session = _skin.create_prompt_session()
    except Exception:
        pt_session = None

    while True:
        try:
            if pt_session:
                line = _skin.get_input(pt_session, project_name="openproject")
            else:
                line = input("openproject> ").strip()
        except (EOFError, KeyboardInterrupt):
            break

        if not line:
            continue

        lower = line.strip().lower()
        if lower in ("quit", "exit", "q"):
            break
        if lower == "help":
            _skin.help(commands)
            continue

        try:
            args = shlex.split(line)
        except ValueError as e:
            _skin.error(f"Parse error: {e}")
            continue

        try:
            cli.main(args=args, standalone_mode=False)
        except SystemExit:
            pass
        except click.exceptions.UsageError as e:
            _skin.error(str(e))
        except Exception as e:
            _skin.error(str(e))

    _skin.print_goodbye()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    cli()


if __name__ == "__main__":
    main()
