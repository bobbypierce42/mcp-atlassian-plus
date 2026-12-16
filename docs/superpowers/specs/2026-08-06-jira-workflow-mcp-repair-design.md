# Jira Workflow MCP Repair Design

## Goal

Repair the existing Jira Cloud workflow-administration tools so a graph-only
workflow update can be inspected, diffed, validated, applied, reread, and
verified without editing existing global statuses or silently losing workflow
rules.

## Architecture

Keep the existing `JiraFetcher` mixins and `jira_mcp` registration. Workflow
payload shape validation remains in `workflow_administration.py`; canonical
normalization, identity-keyed diffs, hashes, and divergence classification live
in `workflow_change_control.py`; server orchestration remains in
`servers/jira.py`. Add small, read-only fixture-backed helpers for rule schema
metadata and workflow history. No arbitrary REST endpoint is introduced.

Status references are the discriminator for existing statuses. Top-level
`statuses` may be omitted or empty for graph-only edits; entries with `id` are
references and do not require status-edit attributes. New statuses retain the
full definition requirements. Read and write status-category vocabularies are
normalized at the boundary.

Normalization sorts identity-keyed collections and removes only volatile rule
IDs before hashing. Diffs report substantive changes separately from cosmetic
array-order and regenerated-ID differences. Apply remains fail-closed:
read, compare version, reject no-ops and unsupported app-owned rule changes,
validate, explicitly write, reread, and verify.

Response shaping defaults to a bounded summary, with explicit `diff` and
`full` detail modes. Snapshots write canonical JSON locally; workflow history
uses Jira's official history endpoints. Jira has no public restore endpoint, so
restore is documented as unsupported rather than simulated.

## Testing and boundaries

The canonical graph, status inventory, known-good update, and malformed payloads
are committed as fixtures. Unit and mocked-HTTP tests cover every new path,
including no-op behavior, permission/stale conflicts, unsupported rules,
normalization, verification, response limits, status parsing, and history.
Live tests remain environment-gated and never print credentials. Existing issue
transition behavior, board/scheme separation, read-only mode, and unrelated
working-tree changes remain untouched.
