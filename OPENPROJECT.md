# OpenProject CLI Harness — SOP

## Software Overview

**OpenProject** is an open-source project management tool with Gantt charts,
Kanban boards, time tracking, and resource planning. It runs as a Docker
container and exposes a REST API v3 (HAL+JSON format).

- **Instance**: http://localhost:8090
- **API Base**: http://localhost:8090/api/v3/
- **Auth**: Basic with `apikey:<token>`
- **Version**: 15.5.1

## Data Model

### Core Entities

| Entity | API Endpoint | Description |
|--------|-------------|-------------|
| Project | `/api/v3/projects` | Container for work packages |
| Work Package | `/api/v3/work_packages` | Tasks, milestones, features, bugs |
| User | `/api/v3/users` | Workers (human or machine) |
| Relation | `/api/v3/relations` | Dependencies between work packages |
| Membership | `/api/v3/memberships` | User-to-project role assignments |
| Type | `/api/v3/types` | WP types: Task, Milestone, etc. |
| Status | `/api/v3/statuses` | Workflow states: New, In progress, Closed |
| Priority | `/api/v3/priorities` | Low, Normal, High, Immediate |

### Key Fields (Work Package)

- `subject` — title
- `scheduleManually` — false enables auto-scheduling
- `startDate`, `dueDate` — YYYY-MM-DD
- `estimatedTime` — ISO 8601 duration (PT8H, PT80H)
- `duration` — auto-calculated from start/due
- `percentageDone` — 0-100
- `_links.assignee` — user assigned to the WP
- `_links.type` — Task, Milestone, Feature, etc.
- `_links.status` — New, In progress, Closed, etc.
- `_links.priority` — Low, Normal, High, Immediate
- `_links.parent` — parent work package (hierarchy)

### Relations

- `follows` / `precedes` — finish-to-start dependency
- `blocks` / `blocked` — blocking relationship
- `relates` — general relationship
- `lag` — delay in days between finish and start

### Auto-Scheduling

When `scheduleManually=false`:
- OpenProject recalculates dates based on dependencies
- `follows` relation: successor starts after predecessor finishes + lag
- Respects non-working days (weekends)

### Machine Planning

Machines are modeled as users with prefix `machine.`:
- `login: "machine.cnc-1"`, `firstName: "CNC"`, `lastName: "Machine 1"`
- Assigned to work packages like any user
- Enables resource planning across human and machine workers

## CLI Command Groups

### project
- `project list` — List all projects
- `project show <id>` — Show project details
- `project create --name <n> [--identifier <id>] [--description <d>]`
- `project delete <id>`

### wp (work packages)
- `wp list [--project <p>] [--status <s>] [--assignee <a>] [--type <t>]`
- `wp show <id>` — Show work package details with relations
- `wp create --project <p> --subject <s> [--type <t>] [--assignee <a>] [--estimate <dur>] [--start <d>] [--due <d>] [--parent <id>] [--version <id>] [--responsible <id>]`
- `wp update <id> [--subject <s>] [--status <s>] [--assignee <a>] [--estimate <dur>] [--start <d>] [--due <d>] [--percent <n>] [--version <id>] [--responsible <id>]`
- `wp delete <id>`
- `wp assign <id> --user <u>` — Assign user to work package
- `wp tree [--project <p>]` — Show work package hierarchy

### user
- `user list` — List all users
- `user show <id>` — Show user details
- `user create --login <l> --first <f> --last <l> --email <e> [--password <p>]`
- `user create-machine --name <n>` — Create machine user (machine.<name>)
- `user delete <id>`
- `user workload [--project <p>]` — Show assigned hours per user

### relation
- `relation list [--wp <id>]` — List relations
- `relation add --from <id> --to <id> --type <follows|blocks|relates> [--lag <days>]`
- `relation delete <id>`

### plan
- `plan gantt [--project <p>]` — ASCII Gantt chart
- `plan critical-path [--project <p>]` — Show critical path
- `plan schedule [--project <p>]` — Trigger auto-scheduling
- `plan workload [--project <p>]` — Resource workload overview

### membership
- `membership list [--project <p>]` — List memberships
- `membership add --project <p> --user <u> --role <r>`
- `membership update <id> --role <r>` — Update membership role
- `membership delete <id>` — Remove membership

### version
- `version list [--project <p>]` — List versions/sprints
- `version show <id>` — Show version details
- `version create --project <p> --name <n> [--start <d>] [--end <d>]`
- `version update <id> [--name <n>] [--status <s>]`
- `version delete <id>`

### time
- `time list [--wp <id>]` — List time entries
- `time log --wp <id> --hours <h> [--date <d>] [--comment <c>]`
- `time update <id> [--hours <h>] [--comment <c>]` — Update time entry
- `time delete <id>`
- `time summary [--project <p>]` — Aggregated time report

### activity
- `activity list <wp_id>` — List WP change history
- `activity comment <wp_id> --message <m>` — Add comment to WP

### category
- `category list [--project <p>]` — List WP categories

### watcher
- `watcher list --wp <id>` — List watchers on a work package
- `watcher add --wp <id> --user <u>` — Add a watcher
- `watcher remove --wp <id> --user <u>` — Remove a watcher

### notification
- `notification list` — List notifications for current user
- `notification read <id>` — Mark notification as read
- `notification read-all` — Mark all notifications as read

### meeting
- `meeting list [--project <p>]` — List meetings
- `meeting show <id>` — Show meeting details

### news
- `news list [--project <p>]` — List project news
- `news show <id>` — Show news article
- `news create --project <p> --title <t> --summary <s> [--body <b>]`

### document
- `document list [--project <p>]` — List project documents
- `document show <id>` — Show document details

### query
- `query list [--project <p>]` — List saved queries
- `query show <id>` — Show query details
- `query delete <id>` — Delete a saved query

### board
- `board list [--project <p>]` — List Kanban boards
- `board show <id>` — Show board details with lists

### attachment
- `attachment list --wp <id>` — List WP attachments
- `attachment show <id>` — Show attachment metadata
- `attachment upload --wp <id> --file <path>` — Upload file to WP
- `attachment download <id> [-o <path>]` — Download attachment
- `attachment delete <id>` — Delete attachment

### export
- `export json [--project <p>]` — Export full project as JSON
- `export csv [--project <p>]` — Export work packages as CSV

## Architecture

```
openproject_backend.py — HTTP client for OpenProject API v3 (HAL+JSON)
  ↕
core/project.py      — Project CRUD
core/workpackage.py  — Work package CRUD, assignment, hierarchy
core/user.py         — User CRUD, machine users
core/relation.py     — Dependency management
core/planning.py     — Scheduling, critical path, workload
core/membership.py   — Project membership: list, add, update, delete
core/version.py      — Sprint/milestone management
core/time_entry.py   — Time tracking: log, list, update, summary, delete
core/activity.py     — WP change history and comments
core/category.py     — Work package categories
core/watcher.py      — WP watcher management
core/notification.py — Notification management
core/meeting.py      — Meeting management
core/news.py         — Project news management
core/document.py     — Project document access
core/query.py        — Saved query management
core/board.py        — Kanban board access
core/attachment.py   — WP attachment management
core/export.py       — JSON/CSV export
core/session.py      — State, undo/redo, API connection
  ↕
openproject_cli.py   — Click CLI + REPL (unified skin)
```
