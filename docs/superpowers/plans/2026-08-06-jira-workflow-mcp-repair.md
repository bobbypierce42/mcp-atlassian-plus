# Jira Workflow MCP Repair Implementation Plan

> **For agentic workers:** This plan is executed inline in the current feature
> worktree. No subagents are used. Steps use checkbox syntax for tracking.

**Goal:** Repair WI-00 through WI-11 from the user-provided
`JIRA-WF-MCP-REPAIR-2026-08-06` specification.

**Architecture:** Preserve the existing Jira Cloud mixins and FastMCP tools.
Use committed fixtures for all tests, identity-keyed canonicalization for
workflow comparison, explicit unsupported boundaries for app-owned rules, and
the existing read/validate/apply/reread safety sequence.

**Tech Stack:** Python 3.10+, Pydantic v2, FastMCP, pytest, uv, Ruff, mypy.

## Global Constraints

- Never write to the MSI workflow or any live project.
- Never call live workflow, scheme, or project write tools during development.
- Use recorded fixtures or a disposable sandbox only.
- Preserve tool descriptions and implement their documented behavior.
- Report every WI as PASS, FAIL, or BLOCKED with acceptance output.
- Do not print credentials or expose arbitrary REST.

### Task 1: Fixtures and status payload boundary

**Files:**
- Create: `tests/fixtures/jira_workflow_admin.py`
- Modify: `src/mcp_atlassian/jira/workflow_administration.py`
- Modify: `src/mcp_atlassian/servers/jira.py`
- Test: `tests/unit/jira/test_workflow_administration.py`
- Test: `tests/unit/servers/test_jira_server.py`

- [ ] Add canonical graph/status fixtures and malformed payload variants.
- [ ] Allow omitted/empty top-level statuses and reference-only entries with
  `id`; normalize `new|indeterminate|done` to write categories.
- [ ] Add tests proving WI-00 through WI-03 and the exact no-write boundary.

### Task 2: Identity-keyed change control

**Files:**
- Modify: `src/mcp_atlassian/jira/workflow_change_control.py`
- Test: `tests/unit/jira/test_workflow_change_control.py`

- [ ] Canonicalize statuses, transitions, and rules by identity while ignoring
  volatile rule IDs.
- [ ] Keep substantive diffs separate from ordering and regenerated-ID noise.
- [ ] Make hashes stable across consecutive reads and no-op reorders.
- [ ] Add tests for shuffled arrays, duplicate rules, status references, and
  volatile IDs.

### Task 3: Verification and response shaping

**Files:**
- Modify: `src/mcp_atlassian/servers/jira.py`
- Modify: `src/mcp_atlassian/jira/workflow_change_control.py`
- Test: `tests/unit/servers/test_jira_server.py`
- Test: `tests/unit/jira/test_workflow_change_control.py`

- [ ] Verify only substantive divergence controls `verified`.
- [ ] Add `response_detail=summary|diff|full` with bounded diff output and
  explicit truncation metadata.
- [ ] Preserve no-op, permission, stale-version, validation, and unsupported
  rule semantics.

### Task 4: Status parsing, capability metadata, and rule schemas

**Files:**
- Modify: `src/mcp_atlassian/servers/jira.py`
- Modify: `src/mcp_atlassian/jira/workflow_administration.py`
- Create: `src/mcp_atlassian/jira/workflow_rule_schemas.py`
- Test: `tests/unit/jira/test_workflow_administration.py`
- Test: `tests/unit/servers/test_jira_server.py`

- [ ] Accept comma-separated strings, JSON arrays, and list-valued MCP inputs.
- [ ] Annotate system, Connect, and Forge capability entries with
  `configurable_via_api` based on documented editor metadata.
- [ ] Expose official native rule parameter metadata, including the one-value
  `previousStatusIds` limit.

### Task 5: Snapshots and workflow history

**Files:**
- Modify: `src/mcp_atlassian/jira/workflow_administration.py`
- Modify: `src/mcp_atlassian/servers/jira.py`
- Test: `tests/unit/jira/test_workflow_administration.py`
- Test: `tests/unit/servers/test_jira_server.py`
- Modify: `docs/guides/jira-administration.mdx`

- [ ] Add local canonical snapshot output and official workflow-history reads.
- [ ] Test snapshot round-trip and exact history request payloads.
- [ ] Document monotonic versions and the absence of a public restore endpoint.

### Task 6: Verification gates

- [ ] Run focused unit and mocked-HTTP tests.
- [ ] Run formatter, linter, type checks, generated tool docs, and full suite.
- [ ] Inspect diff and worktree state; ensure main checkout and unrelated files
  are untouched.
- [ ] Produce the exact required YAML report with acceptance output for WI-00 to
  WI-11.
