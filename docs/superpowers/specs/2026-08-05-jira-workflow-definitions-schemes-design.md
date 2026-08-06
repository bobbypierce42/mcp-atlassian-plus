# Jira Administration MCP Design

## Goal

Add a Cloud-first Jira administration slice to the existing MCP that can inspect,
normalize, diff, validate, and explicitly apply workflow definitions and
workflow-scheme mappings, while also inspecting project setup and administering
only the board settings Jira exposes through official APIs. This slice does not
create or edit issues, transition issues, change sprint membership, move backlog
items, or rank issues.

## Architecture

The feature remains inside the existing `JiraFetcher` mixin composition and the
single `jira_mcp` FastMCP server. A workflow-administration mixin owns official
Jira Cloud v3 workflow endpoints; a workflow-scheme mixin owns scheme read,
draft, project-association, and update endpoints; board settings use a separate
Jira Software Cloud Agile mixin; and project setup uses a separate platform-v3
mixin. A pure Agile-governance module compares observed board/workflow data
without making writes. Pydantic models preserve known fields while allowing
unknown nested rule configuration so an export is lossless. A small
normalization/diff layer provides deterministic snapshots and no-op detection
before any write.

The API-token authentication already configured by `JiraConfig` is reused. The
implementation does not expose arbitrary REST. Jira Cloud is the supported
administration target for this slice; existing Server/Data Center behavior is
not changed or represented as equivalent.

## Change flow

```text
read -> export/normalize -> candidate diff -> no-op check -> official validation
     -> explicit apply -> reread -> normalize -> verification result
```

Workflow updates use `POST /rest/api/3/workflows/update/validation` and
`POST /rest/api/3/workflows/update`. Scheme updates use the official bulk read
and update endpoints, with a separate classic draft/publish path where needed.
Version information is retained and `409` responses are surfaced as stale
configuration conflicts. Scheme status migration is reported as an asynchronous
side effect and is never hidden as an issue operation.

## MCP surface

New tools use the independently filtered `jira_workflows`,
`jira_workflow_schemes`, `jira_board_settings`, `jira_project_admin`, and
`jira_agile_governance` toolsets. Read tools are independently usable.
Validation is non-mutating. Apply tools are write-tagged, protected by
`READ_ONLY_MODE` and the explicit `JIRA_ADMIN_WRITE_ENABLED` gate, and require
an explicit candidate or setting. Existing `jira_transition_issue` remains
exclusively an issue-level transition operation.

### Official API boundaries

- Workflow definitions, capabilities, preview, validation, and update use Jira
  Cloud platform REST v3. Explicit rule keys are compared with Jira's
  capability response; unsupported keys fail closed.
- Workflow schemes and project associations remain a separate configuration
  domain. Scheme changes can cause asynchronous status migrations and are not
  treated as issue transitions.
- Status inventory and usage mapping remain read-only and separate from issue
  transitions. `GET /rest/api/3/statuses/search` with
  `includeGlobalStatuses=true` provides the paginated global catalog;
  `GET /rest/api/3/status/{idOrName}` and `GET /rest/api/3/statuses` provide
  singular and bulk lookup; and the official `workflowUsages` and
  `projectUsages` resources map each status ID to the workflows and projects
  that use it. Status IDs are preserved as strings because Jira commonly
  returns numeric strings and does not guarantee UUID format. Workflow IDs and
  project IDs are independent identifier domains.
- Board configuration, columns/status mappings, WIP, estimation, ranking
  metadata, quick filters, board features, and custom board properties use the
  Jira Software Cloud Agile API. Native column/WIP/estimation/ranking/
  quick-filter writes are reported unsupported because the public API does not
  expose them.
- Project metadata, statuses, features, and typed properties use Jira Cloud
  platform REST v3. Project creation and broad project scheme mutation remain
  outside this slice.
- These administration mixins are Cloud-only. No Data Center endpoint is
  inferred or used as a fallback.

## Verification

Unit and mocked HTTP tests cover models, lossless rule preservation,
normalization, deterministic diffs, exact workflow/scheme/board/project request
payloads, validation failures, no-op writes, permission errors, stale versions,
unsupported rule types, scheme draft/publish, governance findings, and
verification rereads. Live tests remain opt-in and require a disposable Jira
Cloud project/workflow plus `JIRA_URL`, `JIRA_USERNAME`, `JIRA_API_TOKEN`, and a
separate explicit administration-test flag. No credential values are documented
or printed.
