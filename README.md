# cli-anything-openproject

CLI harness for **OpenProject** — project planning, personnel scheduling,
and machine planning from the command line.

## Prerequisites

- **OpenProject** running in Docker at `http://localhost:8090`
- **Python 3.10+**

### Start OpenProject

```bash
cd openproject
docker-compose up -d
```

Default admin credentials: `admin` / `Admin12345!`

## Installation

```bash
cd openproject/agent-harness
pip install -e .
```

Verify installation:

```bash
cli-anything-openproject --help
cli-anything-openproject info
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENPROJECT_URL` | `http://localhost:8090/api/v3/` | API base URL |
| `OPENPROJECT_API_KEY` | (built-in) | API key for authentication |

## Quick Start

```bash
# List projects
cli-anything-openproject project list

# Create a project
cli-anything-openproject project create --name "My Project"

# Create work packages (tasks)
cli-anything-openproject wp create -p my-project -s "Design phase" -e 40 --start 2026-04-01 --due 2026-04-14 --version 5 --responsible 3
cli-anything-openproject wp create -p my-project -s "Build phase" -e 80 --start 2026-04-15 --due 2026-05-15

# Add dependency (Build follows Design)
cli-anything-openproject relation add --from <build_id> --to <design_id> --type follows

# Create machine users
cli-anything-openproject user create-machine --name "cnc-1"
cli-anything-openproject user create-machine --name "laser-cutter-1"

# Assign work to users/machines
cli-anything-openproject wp assign <wp_id> --user <user_id>

# View planning
cli-anything-openproject plan gantt -p my-project
cli-anything-openproject plan critical-path -p my-project
cli-anything-openproject plan workload -p my-project

# Export
cli-anything-openproject export json -p my-project -o project.json
cli-anything-openproject export csv -p my-project -o tasks.csv

# Manage watchers, notifications, meetings, news, documents
cli-anything-openproject watcher list --wp 37
cli-anything-openproject notification list
cli-anything-openproject meeting list -p my-project
cli-anything-openproject news list -p my-project
cli-anything-openproject document list -p my-project

# Manage saved queries, boards, attachments
cli-anything-openproject query list -p my-project
cli-anything-openproject board list -p my-project
cli-anything-openproject attachment list --wp 37
cli-anything-openproject attachment upload --wp 37 --file report.pdf

# JSON output for agents
cli-anything-openproject --json wp list -p my-project
```

## Interactive REPL

```bash
cli-anything-openproject
# Enters REPL mode — type commands without the CLI prefix
# > project list
# > wp create -p my-project -s "New task" -e 8
# > plan gantt -p my-project
# > quit
```

## Command Groups

| Group | Description |
|-------|-------------|
| `project` | Create, list, show, update, delete projects |
| `wp` | Work packages: CRUD, assign, tree view |
| `user` | Users and machines: CRUD, workload |
| `relation` | Dependencies: follows, blocks, relates |
| `membership` | Project membership: list, add, update, delete |
| `version` | Sprint/milestone management: CRUD |
| `time` | Time tracking: log, list, update, summary, delete |
| `activity` | WP change history and comments |
| `category` | Work package categories: list |
| `watcher` | Manage WP watchers: list, add, remove |
| `notification` | Manage notifications: list, read, read-all |
| `meeting` | Manage meetings: list, show |
| `news` | Manage project news: list, show, create |
| `document` | View project documents: list, show |
| `query` | Manage saved queries: list, show, delete |
| `board` | View Kanban boards: list, show |
| `attachment` | Manage WP attachments: list, show, upload, download, delete |
| `plan` | Gantt chart, critical path, auto-scheduling |
| `export` | JSON and CSV export |
| `info` | Instance connection info |

### New in v1.1: Sprint & Time Tracking

```bash
# Manage sprints/milestones
cli-anything-openproject version create -p my-project -n "Sprint 1" --start 2026-04-01 --end 2026-04-14
cli-anything-openproject version list -p my-project
cli-anything-openproject version update 5 --status closed

# Log time on work packages
cli-anything-openproject time log --wp 37 --hours 2.5 --date 2026-03-24 --comment "Design work"
cli-anything-openproject time list --wp 37
cli-anything-openproject time summary

# Add comments / view history
cli-anything-openproject activity comment 37 --message "Design review complete"
cli-anything-openproject activity list 37

# Update projects
cli-anything-openproject project update my-project --name "New Name" --description "Updated"
```

### New in v1.2: Watchers, Notifications, Meetings, News, Documents, Queries, Boards & Attachments

```bash
# Watchers
cli-anything-openproject watcher list --wp 37
cli-anything-openproject watcher add --wp 37 --user 5
cli-anything-openproject watcher remove --wp 37 --user 5

# Notifications
cli-anything-openproject notification list
cli-anything-openproject notification read <id>
cli-anything-openproject notification read-all

# Meetings
cli-anything-openproject meeting list -p my-project
cli-anything-openproject meeting show <id>

# News
cli-anything-openproject news list -p my-project
cli-anything-openproject news show <id>
cli-anything-openproject news create -p my-project --title "Release v1.2" --summary "New features" --body "Details..."

# Documents
cli-anything-openproject document list -p my-project
cli-anything-openproject document show <id>

# Saved Queries
cli-anything-openproject query list -p my-project
cli-anything-openproject query show <id>
cli-anything-openproject query delete <id>

# Kanban Boards
cli-anything-openproject board list -p my-project
cli-anything-openproject board show <id>

# Attachments
cli-anything-openproject attachment list --wp 37
cli-anything-openproject attachment show <id>
cli-anything-openproject attachment upload --wp 37 --file report.pdf
cli-anything-openproject attachment download <id> -o report.pdf
cli-anything-openproject attachment delete <id>

# WP create/update now support --version and --responsible flags
cli-anything-openproject wp create -p my-project -s "Task" --version 5 --responsible 3
cli-anything-openproject wp update 42 --version 5 --responsible 3

# Membership update and delete
cli-anything-openproject membership update <id> --role "Developer"
cli-anything-openproject membership delete <id>

# Time entry update
cli-anything-openproject time update <id> --hours 4.0 --comment "Updated estimate"
```

## Running Tests

```bash
cd openproject/agent-harness
pip install -e ".[dev]"
python -m pytest cli_anything/openproject/tests/ -v -s
```

Force installed command tests:

```bash
CLI_ANYTHING_FORCE_INSTALLED=1 python -m pytest cli_anything/openproject/tests/ -v -s
```
