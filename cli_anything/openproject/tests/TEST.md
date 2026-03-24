# OpenProject CLI — Test Plan & Results

## Test Inventory Plan

- `test_core.py`: ~30 unit tests planned
- `test_full_e2e.py`: ~20 E2E tests planned (real OpenProject API)

## Unit Test Plan (test_core.py)

### Backend utilities
- `_parse_duration_to_hours`: PT8H, P3DT8H, P1W2DT4H, None, empty string
- `_hours_to_duration`: integer hours, fractional hours, zero
- `_extract_id_from_href`: valid hrefs, None, malformed
- `_link_href` / `_link_title`: nested _links extraction

### Session
- Create session with defaults
- Resolve type/status/priority by name
- Undo/redo stack operations
- Cache operations

### Project module
- `_summarize_project`: extract fields from HAL+JSON

### Work package module
- `_summarize_wp`: extract fields from HAL+JSON
- `_summarize_relation`: extract relation fields

### Planning module
- `_wp_duration_days`: from dates, from hours, fallback
- Critical path computation (synthetic graph)

## E2E Test Plan (test_full_e2e.py)

### Workflow 1: Full project lifecycle
1. Create project
2. Create work packages with estimates
3. Add dependencies (follows)
4. Enable auto-scheduling
5. Check Gantt chart
6. Compute critical path
7. Export as JSON and CSV
8. Cleanup: delete project

### Workflow 2: Personnel planning
1. Create worker users
2. Add to project membership
3. Assign workers to tasks
4. Check workload
5. Cleanup

### Workflow 3: Machine planning
1. Create machine users (machine.*)
2. Add to project
3. Assign machines to tasks
4. Check machine workload
5. Cleanup

### Workflow 4: CLI subprocess tests
1. --help
2. --json info
3. --json project list
4. --json wp list
5. Full workflow via subprocess

## Realistic Workflow Scenarios

### Scenario: Productielijn Upgrade
- **Simulates**: Manufacturing production line upgrade with mixed human/machine resources
- **Operations**: Create project -> create tasks (Ontwerp, Fabricage, Installatie, Test) -> add dependencies -> assign workers and machines -> auto-schedule -> critical path -> export
- **Verified**: Correct dependency chain, workload distribution, critical path calculation

---

## Test Results

### Run 2 (Refinement) — 2026-03-24

Added: versions, time entries, activities/comments, categories, project update

```
============================= test session starts =============================
platform win32 -- Python 3.12.8, pytest-8.3.4

test_core.py::TestParseDuration::test_pt8h PASSED
test_core.py::TestParseDuration::test_p3dt8h PASSED
test_core.py::TestParseDuration::test_p1w2dt4h PASSED
test_core.py::TestParseDuration::test_pt0s PASSED
test_core.py::TestParseDuration::test_none PASSED
test_core.py::TestParseDuration::test_empty_string PASSED
test_core.py::TestParseDuration::test_p11d PASSED
test_core.py::TestParseDuration::test_pt30m PASSED
test_core.py::TestParseDuration::test_pt1h30m PASSED
test_core.py::TestHoursToDuration::test_integer PASSED
test_core.py::TestHoursToDuration::test_fractional PASSED
test_core.py::TestHoursToDuration::test_zero PASSED
test_core.py::TestHoursToDuration::test_negative PASSED
test_core.py::TestHoursToDuration::test_large PASSED
test_core.py::TestExtractIdFromHref::test_valid PASSED
test_core.py::TestExtractIdFromHref::test_none PASSED
test_core.py::TestExtractIdFromHref::test_no_match PASSED
test_core.py::TestExtractIdFromHref::test_nested PASSED
test_core.py::TestLinkHelpers::test_link_href PASSED
test_core.py::TestLinkHelpers::test_link_title PASSED
test_core.py::TestLinkHelpers::test_link_href_missing PASSED
test_core.py::TestLinkHelpers::test_link_title_missing PASSED
test_core.py::TestLinkHelpers::test_link_href_null PASSED
test_core.py::TestSummarizeWP::test_basic_fields PASSED
test_core.py::TestSummarizeWP::test_estimated_hours PASSED
test_core.py::TestSummarizeWP::test_schedule_manually PASSED
test_core.py::TestSummarizeRelation::test_basic_fields PASSED
test_core.py::TestSummarizeProject::test_basic_fields PASSED
test_core.py::TestSummarizeVersion::test_basic_fields PASSED         [NEW]
test_core.py::TestSummarizeVersion::test_no_dates PASSED             [NEW]
test_core.py::TestSummarizeTimeEntry::test_basic_fields PASSED       [NEW]
test_core.py::TestSummarizeTimeEntry::test_extract_comment_dict PASSED [NEW]
test_core.py::TestSummarizeTimeEntry::test_extract_comment_string PASSED [NEW]
test_core.py::TestSummarizeTimeEntry::test_extract_comment_none PASSED [NEW]
test_core.py::TestSummarizeActivity::test_basic_fields PASSED        [NEW]
test_core.py::TestSummarizeActivity::test_changes PASSED             [NEW]
test_core.py::TestWPDurationDays::test_from_dates PASSED
test_core.py::TestWPDurationDays::test_from_hours PASSED
test_core.py::TestWPDurationDays::test_fallback PASSED
test_core.py::TestWPDurationDays::test_same_day PASSED
test_full_e2e.py::TestConnection::test_ping PASSED
test_full_e2e.py::TestConnection::test_list_types PASSED
test_full_e2e.py::TestConnection::test_list_statuses PASSED
test_full_e2e.py::TestConnection::test_list_priorities PASSED
test_full_e2e.py::TestProjectCRUD::test_create_and_delete PASSED
test_full_e2e.py::TestProjectCRUD::test_list_projects PASSED
test_full_e2e.py::TestWorkPackageCRUD::test_create_with_estimates PASSED
test_full_e2e.py::TestWorkPackageCRUD::test_update_work_package PASSED
test_full_e2e.py::TestWorkPackageCRUD::test_tree_view PASSED
test_full_e2e.py::TestRelations::test_follows_relation PASSED
test_full_e2e.py::TestRelations::test_list_relations PASSED
test_full_e2e.py::TestUserManagement::test_create_user PASSED
test_full_e2e.py::TestUserManagement::test_create_machine PASSED
test_full_e2e.py::TestPersonnelPlanning::test_full_personnel_workflow PASSED
test_full_e2e.py::TestMachinePlanning::test_machine_workflow PASSED
test_full_e2e.py::TestPlanning::test_critical_path PASSED
test_full_e2e.py::TestPlanning::test_gantt_chart PASSED
test_full_e2e.py::TestExport::test_export_json PASSED
test_full_e2e.py::TestExport::test_export_csv PASSED
test_full_e2e.py::TestVersionManagement::test_version_lifecycle PASSED [NEW]
test_full_e2e.py::TestTimeEntryManagement::test_log_and_delete_time PASSED [NEW]
test_full_e2e.py::TestActivityManagement::test_list_activities_and_add_comment PASSED [NEW]
test_full_e2e.py::TestCategoryManagement::test_list_categories PASSED [NEW]
test_full_e2e.py::TestProjectUpdate::test_update_project PASSED      [NEW]
test_full_e2e.py::TestCLISubprocess::test_help PASSED
test_full_e2e.py::TestCLISubprocess::test_info_json PASSED
test_full_e2e.py::TestCLISubprocess::test_project_list_json PASSED
test_full_e2e.py::TestCLISubprocess::test_wp_list_json PASSED
test_full_e2e.py::TestCLISubprocess::test_user_list_json PASSED
test_full_e2e.py::TestCLISubprocess::test_full_workflow_subprocess PASSED

============================= 70 passed in 16.67s =============================
```

### Run 3 (Refinement 2) — 2026-03-24

Added: watchers, notifications, meetings, news, documents, queries, boards, attachments, membership update/delete, time entry update, WP version/responsible flags, category create guard

```
============================= test session starts =============================
platform win32 -- Python 3.12.8, pytest-8.3.4

test_core.py::TestParseDuration::test_pt8h PASSED
test_core.py::TestParseDuration::test_p3dt8h PASSED
test_core.py::TestParseDuration::test_p1w2dt4h PASSED
test_core.py::TestParseDuration::test_pt0s PASSED
test_core.py::TestParseDuration::test_none PASSED
test_core.py::TestParseDuration::test_empty_string PASSED
test_core.py::TestParseDuration::test_p11d PASSED
test_core.py::TestParseDuration::test_pt30m PASSED
test_core.py::TestParseDuration::test_pt1h30m PASSED
test_core.py::TestHoursToDuration::test_integer PASSED
test_core.py::TestHoursToDuration::test_fractional PASSED
test_core.py::TestHoursToDuration::test_zero PASSED
test_core.py::TestHoursToDuration::test_negative PASSED
test_core.py::TestHoursToDuration::test_large PASSED
test_core.py::TestExtractIdFromHref::test_valid PASSED
test_core.py::TestExtractIdFromHref::test_none PASSED
test_core.py::TestExtractIdFromHref::test_no_match PASSED
test_core.py::TestExtractIdFromHref::test_nested PASSED
test_core.py::TestLinkHelpers::test_link_href PASSED
test_core.py::TestLinkHelpers::test_link_title PASSED
test_core.py::TestLinkHelpers::test_link_href_missing PASSED
test_core.py::TestLinkHelpers::test_link_title_missing PASSED
test_core.py::TestLinkHelpers::test_link_href_null PASSED
test_core.py::TestSummarizeWP::test_basic_fields PASSED
test_core.py::TestSummarizeWP::test_estimated_hours PASSED
test_core.py::TestSummarizeWP::test_schedule_manually PASSED
test_core.py::TestSummarizeRelation::test_basic_fields PASSED
test_core.py::TestSummarizeProject::test_basic_fields PASSED
test_core.py::TestSummarizeVersion::test_basic_fields PASSED
test_core.py::TestSummarizeVersion::test_no_dates PASSED
test_core.py::TestSummarizeTimeEntry::test_basic_fields PASSED
test_core.py::TestSummarizeTimeEntry::test_extract_comment_dict PASSED
test_core.py::TestSummarizeTimeEntry::test_extract_comment_string PASSED
test_core.py::TestSummarizeTimeEntry::test_extract_comment_none PASSED
test_core.py::TestSummarizeActivity::test_basic_fields PASSED
test_core.py::TestSummarizeActivity::test_changes PASSED
test_core.py::TestSummarizeWPVersionResponsible::test_version_link PASSED     [NEW]
test_core.py::TestSummarizeWPVersionResponsible::test_responsible_link PASSED  [NEW]
test_core.py::TestSummarizeWatcher::test_basic_fields PASSED                  [NEW]
test_core.py::TestSummarizeNotification::test_basic_fields PASSED             [NEW]
test_core.py::TestSummarizeMeeting::test_basic_fields PASSED                  [NEW]
test_core.py::TestSummarizeNews::test_basic_fields PASSED                     [NEW]
test_core.py::TestSummarizeNews::test_no_body PASSED                          [NEW]
test_core.py::TestSummarizeDocument::test_basic_fields PASSED                 [NEW]
test_core.py::TestSummarizeQuery::test_basic_fields PASSED                    [NEW]
test_core.py::TestSummarizeBoard::test_basic_fields PASSED                    [NEW]
test_core.py::TestSummarizeBoard::test_with_lists PASSED                      [NEW]
test_core.py::TestSummarizeAttachment::test_basic_fields PASSED               [NEW]
test_core.py::TestSummarizeAttachment::test_content_type PASSED               [NEW]
test_core.py::TestWPDurationDays::test_from_dates PASSED
test_core.py::TestWPDurationDays::test_from_hours PASSED
test_core.py::TestWPDurationDays::test_fallback PASSED
test_core.py::TestWPDurationDays::test_same_day PASSED
test_full_e2e.py::TestConnection::test_ping PASSED
test_full_e2e.py::TestConnection::test_list_types PASSED
test_full_e2e.py::TestConnection::test_list_statuses PASSED
test_full_e2e.py::TestConnection::test_list_priorities PASSED
test_full_e2e.py::TestProjectCRUD::test_create_and_delete PASSED
test_full_e2e.py::TestProjectCRUD::test_list_projects PASSED
test_full_e2e.py::TestWorkPackageCRUD::test_create_with_estimates PASSED
test_full_e2e.py::TestWorkPackageCRUD::test_update_work_package PASSED
test_full_e2e.py::TestWorkPackageCRUD::test_tree_view PASSED
test_full_e2e.py::TestRelations::test_follows_relation PASSED
test_full_e2e.py::TestRelations::test_list_relations PASSED
test_full_e2e.py::TestUserManagement::test_create_user PASSED
test_full_e2e.py::TestUserManagement::test_create_machine PASSED
test_full_e2e.py::TestPersonnelPlanning::test_full_personnel_workflow PASSED
test_full_e2e.py::TestMachinePlanning::test_machine_workflow PASSED
test_full_e2e.py::TestPlanning::test_critical_path PASSED
test_full_e2e.py::TestPlanning::test_gantt_chart PASSED
test_full_e2e.py::TestExport::test_export_json PASSED
test_full_e2e.py::TestExport::test_export_csv PASSED
test_full_e2e.py::TestVersionManagement::test_version_lifecycle PASSED
test_full_e2e.py::TestTimeEntryManagement::test_log_and_delete_time PASSED
test_full_e2e.py::TestActivityManagement::test_list_activities_and_add_comment PASSED
test_full_e2e.py::TestCategoryManagement::test_list_categories PASSED
test_full_e2e.py::TestProjectUpdate::test_update_project PASSED
test_full_e2e.py::TestWatcherManagement::test_watcher_workflow PASSED         [NEW]
test_full_e2e.py::TestNotificationManagement::test_list_notifications PASSED  [NEW]
test_full_e2e.py::TestNotificationManagement::test_read_all PASSED            [NEW]
test_full_e2e.py::TestMeetingManagement::test_list_meetings PASSED            [NEW]
test_full_e2e.py::TestMeetingManagement::test_show_meeting PASSED             [NEW]
test_full_e2e.py::TestNewsManagement::test_create_and_list PASSED             [NEW]
test_full_e2e.py::TestNewsManagement::test_show_news PASSED                   [NEW]
test_full_e2e.py::TestDocumentManagement::test_list_documents PASSED          [NEW]
test_full_e2e.py::TestQueryManagement::test_list_queries PASSED               [NEW]
test_full_e2e.py::TestQueryManagement::test_show_query PASSED                 [NEW]
test_full_e2e.py::TestBoardManagement::test_list_boards PASSED                [NEW]
test_full_e2e.py::TestBoardManagement::test_show_board PASSED                 [NEW]
test_full_e2e.py::TestAttachmentManagement::test_attachment_workflow PASSED    [NEW]
test_full_e2e.py::TestMembershipCRUD::test_update_and_delete PASSED           [NEW]
test_full_e2e.py::TestCategoryCreate::test_category_not_supported PASSED      [NEW]
test_full_e2e.py::TestWPVersionAssignment::test_assign_version PASSED         [NEW]
test_full_e2e.py::TestWPResponsible::test_assign_responsible PASSED           [NEW]
test_full_e2e.py::TestTimeEntryUpdate::test_update_time_entry PASSED          [NEW]
test_full_e2e.py::TestCLISubprocess::test_help PASSED
test_full_e2e.py::TestCLISubprocess::test_info_json PASSED
test_full_e2e.py::TestCLISubprocess::test_project_list_json PASSED
test_full_e2e.py::TestCLISubprocess::test_wp_list_json PASSED
test_full_e2e.py::TestCLISubprocess::test_user_list_json PASSED
test_full_e2e.py::TestCLISubprocess::test_full_workflow_subprocess PASSED

============================ 101 passed in 23.01s =============================
```

### Summary Statistics

| Metric | Value |
|--------|-------|
| Total tests | 101 |
| Passed | 101 |
| Failed | 0 |
| Pass rate | 100% |
| Unit tests (test_core.py) | 53 (+13 new) |
| E2E tests (test_full_e2e.py) | 48 (+18 new) |
| Execution time | 23.01s |

### Coverage Notes

- Unit tests cover all backend utilities, data summarization for all entities
- E2E tests cover: project lifecycle, personnel planning, machine planning, dependencies, critical path, Gantt, export, **versions/sprints, time entries, activities/comments, categories, project update**, **watchers, notifications, meetings, news, documents, queries, boards, attachments, membership update/delete, time entry update, WP version/responsible assignment**
- CLI subprocess tests use installed `cli-anything-openproject.EXE` from PATH
- All E2E tests create/cleanup their own data with unique identifiers for idempotency
- User deletion falls back to locking when API key lacks delete permission
- No regressions from refinement -- all 70 original tests continue to pass
- 31 new tests added in refinement 2 covering all new command groups and features
