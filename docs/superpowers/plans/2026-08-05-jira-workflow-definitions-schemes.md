# Jira Administration MCP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend the existing MCP with Cloud-first Jira administration for
workflow definitions, workflow schemes, project setup, supported board settings,
and read-only Agile governance, including safe inspection, deterministic
export/diff, validation, controlled apply, and reread verification.

**Architecture:** Extend the existing `JiraFetcher` through focused workflow,
workflow-scheme, board-settings, and project-administration mixins. Keep Agile
governance as a pure read-only policy module. Add lossless Pydantic models and a
small change-control module; register tools on the existing `jira_mcp` server
under separate toolsets. Use only official Jira Cloud platform v3 and Jira
Software Agile endpoints plus the repository's existing auth, error,
read-only, and tool-filtering paths.

## Current handoff status (2026-08-06)

Implementation, unit/mocked-HTTP coverage, credential-gated integration coverage,
documentation generation, linting, typing, full local test coverage, and review
hardening are complete, including the read-only global status inventory and
workflow/project usage map. The default integration collection skips because no
live credentials or disposable Jira fixture were provided. The prior workflow
administration changes are committed locally; the status-inventory extension is
currently uncommitted in this worktree. Nothing has been pushed or published.

**Tech Stack:** Python 3.10+, `atlassian-python-api`, Pydantic v2, FastMCP, pytest, uv, Ruff, mypy.

## Global Constraints

- Do not create or edit Jira issues.
- Do not call or change `jira_transition_issue` or any individual issue transition behavior.
- Do not change sprint membership, move issues to backlog, or rank issues.
- Do not expose arbitrary REST.
- Use official Jira Cloud REST v3 workflow and scheme endpoints only.
- Preserve unknown workflow rule/action/validator/condition/trigger fields.
- A no-op candidate must make zero Jira write calls.
- Every apply path must read, diff, validate, apply, reread, and verify.
- Surface permission failures, stale versions, unsupported rules, incomplete payloads, and verification mismatches distinctly.
- Keep live tests environment-gated and never print credentials.
- Use existing `JiraConfig` API-token authentication and `READ_ONLY_MODE`.
- Do not claim Data Center parity for this administration slice.
- Keep `jira_transition_issue` exclusively for individual ticket transitions.
- Keep native board columns, WIP, estimation, ranking, quick-filter definition,
  and private UI operations out of the tool surface when the official API does
  not support them.
- Do not conflate projects, workflow schemes, board settings, or issue
  configuration with one another.
- Use `uv`; do not use `pip`.
- Do not push or create a pull request.

---

### Task 1: Establish the workflow administration contract

**Files:**
- Modify: `docs/superpowers/specs/2026-08-05-jira-workflow-definitions-schemes-design.md`
- Modify: `docs/superpowers/plans/2026-08-05-jira-workflow-definitions-schemes.md`
- Test: no code test; review the contract against official Jira Cloud documentation

**Interfaces:**
- Consumes: the repository architecture and the official workflow/scheme API contract.
- Produces: the explicit endpoint, boundary, and result semantics used by all later tasks.

- [x] **Step 1: Record the supported official endpoints**

  Use these endpoint families only:

  ```text
  GET  /rest/api/3/workflows/search
  POST /rest/api/3/workflows
  GET  /rest/api/3/workflows/capabilities
  POST /rest/api/3/workflows/preview
  POST /rest/api/3/workflows/update/validation
  POST /rest/api/3/workflows/update
  POST /rest/api/3/workflowscheme/read
  POST /rest/api/3/workflowscheme/update
  GET  /rest/api/3/workflowscheme/project
  PUT  /rest/api/3/workflowscheme/project
  POST /rest/api/3/workflowscheme/{id}/createdraft
  GET/PUT/DELETE /rest/api/3/workflowscheme/{id}/draft
  POST /rest/api/3/workflowscheme/{id}/draft/publish
  GET  /rest/agile/1.0/board
  GET  /rest/agile/1.0/board/{boardId}/configuration
  GET/PUT /rest/agile/1.0/board/{boardId}/features
  GET/PUT/DELETE /rest/agile/1.0/board/{boardId}/properties/{propertyKey}
  GET  /rest/api/3/project/{projectIdOrKey}
  GET/PUT /rest/api/3/project/{projectIdOrKey}/features/{featureKey}
  GET/PUT/DELETE /rest/api/3/project/{projectIdOrKey}/properties/{propertyKey}
  ```

- [x] **Step 2: Record the non-goals**

  The implementation must not add issue creation, issue updates, issue
  transitions, sprint membership changes, backlog moves, ranking, board issue
  moves, or a generic REST escape hatch.

- [x] **Step 3: Record the side-effect rule**

  A workflow-scheme update may cause Jira to migrate issue statuses. The result
  must label this asynchronous configuration side effect and wait for the
  returned task when Jira provides one.

- [x] **Step 4: Review the contract before code**

  Verify that board settings and project administration remain separate
  toolsets, that unsupported native board writes are excluded, and that project
  creation is not included.

### Task 2: Add lossless workflow and scheme models

**Files:**
- Create: `src/mcp_atlassian/models/jira/workflow_admin.py`
- Create: `src/mcp_atlassian/models/jira/workflow_scheme.py`
- Modify: `src/mcp_atlassian/models/jira/__init__.py`
- Test: `tests/unit/models/test_jira_workflow_admin_models.py`
- Test: `tests/unit/models/test_jira_workflow_scheme_models.py`

**Interfaces:**
- Consumes: JSON dictionaries returned by Jira Cloud v3.
- Produces: `JiraWorkflowDefinition`, `JiraWorkflowVersion`, `JiraWorkflowStatus`,
  `JiraWorkflowTransition`, `JiraWorkflowCapabilities`, `JiraWorkflowScheme`,
  `JiraWorkflowValidationResult`, and `JiraWorkflowChangeResult` models.

- [x] **Step 1: Write failing model tests**

  Test that a fixture containing a transition with `conditions`, `validators`,
  `actions`, `triggers`, `properties`, and an unknown nested rule field can be
  parsed and serialized without dropping any key. Test that version IDs and
  version numbers survive round-trip. Test that a validation response preserves
  errors, warnings, element references, and raw response data.

- [x] **Step 2: Run the model tests and verify the expected missing-model failure**

  Run:

  ```bash
  uv run pytest tests/unit/models/test_jira_workflow_admin_models.py tests/unit/models/test_jira_workflow_scheme_models.py -q
  ```

  Expected: collection errors because the new model modules do not yet exist.

- [x] **Step 3: Implement models with controlled extra-field preservation**

  Use Pydantic v2 `ConfigDict(extra="allow")` for graph elements and retain a
  raw dictionary for nested rule configurations. Keep `JiraTransition` unchanged.
  `from_api_response()` must accept the API's camelCase keys and
  `to_simplified_dict()` must return JSON-compatible values.

- [x] **Step 4: Run the model tests**

  Run the same command and verify all model tests pass.

- [x] **Step 5: Run the existing workflow model regression test**

  Run:

  ```bash
  uv run pytest tests/unit/models/test_jira_workflow_model.py -q
  ```

  Verify the existing issue-transition model behavior is unchanged.

### Task 3: Implement normalization, deterministic diff, and change results

**Files:**
- Create: `src/mcp_atlassian/jira/workflow_change_control.py`
- Test: `tests/unit/jira/test_workflow_change_control.py`

**Interfaces:**
- Consumes: raw workflow/scheme dictionaries or the new models.
- Produces:
  - `normalize_workflow_payload(payload: Mapping[str, Any]) -> dict[str, Any]`
  - `diff_workflow_payload(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[dict[str, Any]]`
  - `workflow_hash(payload: Mapping[str, Any]) -> str`
  - `build_change_result(...) -> dict[str, Any]`

- [x] **Step 1: Write failing normalization and diff tests**

  Cover these cases:

  ```python
  def test_identical_workflow_has_empty_diff(): ...
  def test_normalization_is_deterministic_for_unordered_rule_parameters(): ...
  def test_transition_and_rule_order_is_preserved(): ...
  def test_unknown_rule_fields_survive_normalization(): ...
  def test_diff_reports_json_paths_and_change_types(): ...
  ```

  The tests must assert real returned values, not only mock calls.

- [x] **Step 2: Run the tests and verify they fail for missing helpers**

  ```bash
  uv run pytest tests/unit/jira/test_workflow_change_control.py -q
  ```

- [x] **Step 3: Implement canonical normalization**

  Recursively sort object keys, normalize only explicitly unordered collections,
  preserve graph/list order for statuses, transitions, actions, validators,
  conditions, and triggers, and serialize with stable JSON separators before
  hashing.

- [x] **Step 4: Implement JSON-path-like add/remove/replace diffs**

  Return stable operations with `path`, `operation`, `before`, and `after`.
  Include counts for additions, removals, and replacements. Return an explicit
  `write_performed: false` change result for an empty diff.

- [x] **Step 5: Run the tests and verify they pass**

  Run the same focused command and verify all normalization/diff tests pass.

### Task 4: Add explicit v3 GET transport and workflow mixin operations

**Files:**
- Modify: `src/mcp_atlassian/jira/client.py`
- Create: `src/mcp_atlassian/jira/workflow_administration.py`
- Modify: `src/mcp_atlassian/jira/__init__.py`
- Test: `tests/unit/jira/test_workflow_administration.py`

**Interfaces:**
- Consumes: `JiraClient` auth/config and official workflow endpoints.
- Produces:
  - `get_workflow_search(...)`
  - `get_workflows(...)`
  - `get_workflow_capabilities()`
  - `preview_workflow_update(payload)`
  - `validate_workflow_update(payload, validation_levels)`
  - `apply_workflow_update(payload)`

- [x] **Step 1: Write failing HTTP payload tests**

  Assert that the mixin calls the v3 resource URL and sends exact JSON bodies:

  ```python
  {"workflowIds": ["workflow-id"]}
  {"payload": candidate, "validationOptions": {"levels": ["ERROR", "WARNING"]}}
  candidate
  ```

  Test search pagination, capabilities retrieval, HTTP 403 propagation, HTTP
  409 propagation, and that the existing `_post_api3` issue-transition payload
  remains unchanged.

- [x] **Step 2: Run the tests and verify the missing mixin failure**

  ```bash
  uv run pytest tests/unit/jira/test_workflow_administration.py -q
  ```

- [x] **Step 3: Add `_get_api3` without changing existing v2 helpers**

  Build the URL through `self.jira.resource_url(resource, api_version="3")` and
  call the existing Jira client. Keep pagination local to workflow search so the
  existing Cloud-only `get_paged()` behavior is not changed globally.

- [x] **Step 4: Implement read operations**

  Return raw dictionaries for complete exports and typed models for structured
  responses. Do not simplify away graph fields.

- [x] **Step 5: Implement preview and validation**

  Reject non-dictionary or incomplete candidate payloads before making a request.
  Use the official validation endpoint for dry-run behavior and return a typed
  validation result.

- [x] **Step 6: Implement apply as a low-level operation**

  Send only a validated, non-empty candidate payload. Let the caller provide the
  expected workflow version and preserve Jira's conflict response rather than
  retrying a stale write.

- [x] **Step 7: Run the focused tests and the existing transition tests**

  ```bash
  uv run pytest tests/unit/jira/test_workflow_administration.py tests/unit/jira/test_transitions.py -q
  ```

### Task 5: Add workflow-scheme reads, mappings, drafts, and controlled updates

**Files:**
- Create: `src/mcp_atlassian/jira/workflow_schemes.py`
- Modify: `src/mcp_atlassian/jira/__init__.py`
- Test: `tests/unit/jira/test_workflow_schemes.py`

**Interfaces:**
- Consumes: official scheme read/update and draft endpoints.
- Produces:
  - `read_workflow_schemes(project_ids, workflow_scheme_ids)`
  - `get_workflow_scheme_project_associations(project_ids)`
  - `update_workflow_scheme(payload)`
  - `create_workflow_scheme_draft(scheme_id)`
  - `publish_workflow_scheme_draft(scheme_id, mapping_options)`

- [x] **Step 1: Write failing scheme HTTP tests**

  Cover exact bodies for bulk reads, project associations, scheme updates, draft
  creation, and publishing. Cover 403, 409, a 303 task response, and a reread
  after update. Assert that no apply method is called for an empty candidate diff.

- [x] **Step 2: Run the tests and verify the missing mixin failure**

  ```bash
  uv run pytest tests/unit/jira/test_workflow_schemes.py -q
  ```

- [x] **Step 3: Implement scheme reads and association reads**

  Use `POST /rest/api/3/workflowscheme/read` for bulk retrieval and
  `GET /rest/api/3/workflowscheme/project` for associations. Preserve workflow
  version and status-mapping fields.

- [x] **Step 4: Implement the newer scheme update path**

  Send `POST /rest/api/3/workflowscheme/update` only after candidate validation
  and a non-empty diff. Return a task reference when Jira responds with an
  asynchronous operation.

- [x] **Step 5: Implement classic draft/publish operations**

  Keep draft creation, draft mutation, and publish as distinct operations. Do not
  automatically publish a draft from a generic apply call.

- [x] **Step 6: Implement bounded task polling and reread verification**

  Follow Jira's returned task reference, stop on success/failure/timeout, then
  reread the scheme and compare normalized state. Do not retry a conflict with a
  newly fetched version inside the same apply call.

- [x] **Step 7: Run focused scheme and model tests**

  ```bash
  uv run pytest tests/unit/jira/test_workflow_schemes.py tests/unit/models/test_jira_workflow_scheme_models.py -q
  ```

### Task 6: Register workflow and scheme MCP tools

**Files:**
- Modify: `src/mcp_atlassian/servers/jira.py`
- Modify: `src/mcp_atlassian/utils/toolsets.py`
- Modify: `tests/unit/servers/test_jira_server.py`
- Modify: `tests/unit/servers/test_mcp_protocol.py`
- Modify: `tests/unit/utils/test_toolsets.py`

**Interfaces:**
- Consumes: the two new mixins and change-control result.
- Produces these initial tools:
  - `jira_list_workflows`
  - `jira_get_workflow`
  - `jira_get_workflow_capabilities`
  - `jira_export_workflow`
  - `jira_diff_workflow`
  - `jira_validate_workflow_update`
  - `jira_apply_workflow_update`
  - `jira_get_workflow_schemes`
  - `jira_get_workflow_scheme_project_associations`
  - `jira_update_workflow_scheme`
  - `jira_create_workflow_scheme_draft`
  - `jira_publish_workflow_scheme_draft`

- [x] **Step 1: Write failing server and filtering tests**

  Assert every new tool has exactly one toolset tag, read tools have
  `readOnlyHint`, write tools have `write` tags and `@check_write_access`, and
  `READ_ONLY_MODE` hides/blocks every write tool. Assert `jira_transition_issue`
  remains tagged `jira_transitions` and is not reclassified.

- [x] **Step 2: Run the tests and verify registration failures**

  ```bash
  uv run pytest tests/unit/servers/test_jira_server.py tests/unit/servers/test_mcp_protocol.py tests/unit/utils/test_toolsets.py -q
  ```

- [x] **Step 3: Add `jira_workflows` and `jira_workflow_schemes` definitions**

  Keep both default-disabled like other administrative Jira toolsets. Document
  that the repository's current unset-`TOOLSETS` compatibility behavior enables
  all toolsets, so production users should explicitly set `TOOLSETS` and/or
  `READ_ONLY_MODE=true`.

- [x] **Step 4: Register read tools**

  Accept small scalar filters directly and JSON candidate payloads as validated
  strings where nested graph payloads are required. Return indented JSON with
  `ensure_ascii=False`, matching current server conventions.

- [x] **Step 5: Register validation and apply tools**

  Require an explicit candidate payload and expected target/version fields. Run
  read/diff/no-op/validate/apply/reread/verify in the server-facing operation.
  Return a structured change summary rather than a success-only string.

- [x] **Step 6: Update tool-count and filtering assertions**

  Update only the expected Jira/toolset counts and add explicit assertions for
  the new tool names. Do not change Confluence counts or unrelated tool tags.

- [x] **Step 7: Run the focused server suite**

  ```bash
  uv run pytest tests/unit/servers/test_jira_server.py tests/unit/servers/test_mcp_protocol.py tests/unit/utils/test_toolsets.py -q
  ```

### Task 6A: Add project, board, and Agile governance administration

**Files:**
- Create: `src/mcp_atlassian/jira/board_settings.py`
- Create: `src/mcp_atlassian/jira/project_administration.py`
- Create: `src/mcp_atlassian/jira/agile_governance.py`
- Create: `src/mcp_atlassian/models/jira/board_settings.py`
- Create: `src/mcp_atlassian/models/jira/project_administration.py`
- Modify: `src/mcp_atlassian/servers/jira.py`
- Modify: `src/mcp_atlassian/utils/toolsets.py`

**Contract:**

- Keep `jira_board_settings`, `jira_project_admin`, and
  `jira_agile_governance` separate from workflow definitions and existing issue
  Agile operations.
- Preserve permission and unsupported-operation errors; do not turn an
  inaccessible board or project into an empty configuration.
- Use the official Jira Software Agile API for board settings and platform v3
  for project setup. Reject Data Center requests for these Cloud-only tools.
- Apply only feature/property writes that the API documents, detect no-ops,
  reread, and return a structured verification result.
- Keep native board column, WIP, estimation, ranking, and quick-filter
  definition writes out of scope.

**Test checkpoints:**

- Exact Agile and platform-v3 paths and bodies.
- Unknown-field-preserving response models.
- No-op feature/property updates with no write call.
- Permission and 404 handling for property reads/deletes.
- Deterministic board/workflow governance findings.
- Tool filtering, read-only mode, and the explicit admin-write gate.

### Task 6B: Add the read-only Jira status inventory and usage map

**Files:**
- Create: `src/mcp_atlassian/jira/status_administration.py`
- Create: `src/mcp_atlassian/models/jira/status_administration.py`
- Modify: `src/mcp_atlassian/jira/__init__.py`
- Modify: `src/mcp_atlassian/models/jira/__init__.py`
- Modify: `src/mcp_atlassian/servers/jira.py`
- Modify: `scripts/generate_tool_docs.py`
- Modify: `docs/guides/jira-administration.mdx`
- Test: `tests/unit/jira/test_status_administration.py`
- Test: `tests/unit/models/test_jira_status_administration_models.py`
- Test: `tests/unit/servers/test_jira_server.py`

**Contract:**

- Keep status inventory and usage mapping read-only under the existing
  `jira_workflows` toolset; do not change `jira_transition_issue`.
- Use only the official Cloud endpoints for paginated status search, singular
  and bulk lookup, workflow usage, and project usage.
- Preserve status IDs as strings. Jira commonly returns numeric strings, while
  workflow usage IDs can be UUID-shaped; these identifiers must not be merged
  or generated.
- Fail closed on malformed pages, repeated continuation tokens, missing usage
  IDs, or Data Center requests. Do not convert permission failures into empty
  maps.

**Test checkpoints:**

- Model round-trip preserves IDs, scope, status category, pagination, and
  unknown fields.
- Mocked HTTP tests cover search pagination, lookup quoting, usage cursors,
  exact payloads, mapping, and malformed responses.
- Server tests verify read-only registration and string-preserving ID parsing.
- Optional live coverage remains gated by the existing disposable Jira Cloud
  administration flags and rereads the returned status map.

- [x] Add lossless status models and Cloud-only status client operations.
- [x] Register `jira_list_statuses`, `jira_get_status`, and `jira_map_statuses`
  under the existing read-only `jira_workflows` toolset.
- [x] Add focused mocked HTTP/model/server tests and credential-gated live
  inventory/map coverage.
- [x] Update the administration guide, API boundary spec, generated tool docs,
  and repository tool-count metadata.

### Task 7: Add generated tool documentation and safe Jira/Claude Desktop guidance

**Files:**
- Modify: `scripts/generate_tool_docs.py`
- Create or modify: `docs/tools/jira-workflows.mdx`
- Modify: `docs/tools-reference.mdx`
- Modify: `docs/configuration.mdx`
- Test: `tests/unit` generated-doc check via the repository script

**Interfaces:**
- Consumes: registered tool metadata and the official Cloud API boundaries.
- Produces: discoverable tool docs and a credential-free Claude Desktop test path.

- [x] **Step 1: Add workflow categories and tool mappings**

  Add the new tool names to the generated documentation mapping and describe
  ticket transitions versus workflow-definition edits explicitly.

- [x] **Step 2: Document safe examples**

  Include inspect, export, diff, validation, and apply examples using placeholder
  values only. Document `TOOLSETS=jira_workflows,jira_workflow_schemes`,
  `READ_ONLY_MODE=true` for inspection, required Jira permissions/scopes, Cloud
  limitations, stale versions, scheme status migration, and local snapshot
  rollback guidance.

- [x] **Step 3: Generate and check docs**

  ```bash
  uv run python scripts/generate_tool_docs.py
  uv run python scripts/generate_tool_docs.py --check
  ```

- [x] **Step 4: Document Claude Desktop configuration without credentials**

  Point Claude Desktop at the existing local MCP launch command and explain that
  the server reads `JIRA_URL`, `JIRA_USERNAME`, and `JIRA_API_TOKEN` from the
  environment. Do not put token values in the repository or example JSON.

### Task 8: Add opt-in live Jira Cloud integration coverage

**Files:**
- Modify: `tests/integration/conftest.py`
- Create: `tests/integration/test_jira_workflow_admin.py`
- Modify: `tests/integration/README.md`

**Interfaces:**
- Consumes: the environment-gated existing Jira integration fixtures.
- Produces: an explicitly opt-in disposable workflow/scheme verification path.

- [x] **Step 1: Add a separate administration-test gate**

  Require `--integration`, `--use-real-data`, a dedicated flag such as
  `--use-real-admin-data`, all existing Jira credentials, and a disposable test
  project/workflow identifier. Skip without all gates.

- [x] **Step 2: Write read-only live tests**

  Retrieve and normalize a known workflow, retrieve its scheme and project
  association, and assert that the result contains a version.

- [x] **Step 3: Write the gated dry-run/apply test**

  Export a snapshot, construct a supported non-destructive metadata change,
  validate it, apply only when explicitly enabled, reread it, verify the diff,
  and restore the snapshot or delete the disposable fixture during cleanup.

- [x] **Step 4: Run the default integration collection without credentials**

  ```bash
  uv run pytest tests/integration/ -q
  ```

  Verify the new live tests skip rather than attempting authentication.

### Task 9: Full verification and local handoff

**Files:**
- No additional production files; inspect the complete diff and generated docs.

**Interfaces:**
- Consumes: all implementation tasks.
- Produces: a locally committed, test-backed feature branch ready for Claude Desktop testing; no push or PR.

- [x] **Step 1: Run formatting, lint, typing, and the full test suite**

  ```bash
  pre-commit run --all-files
  uv run pytest -xvs
  uv run pytest --cov=src/mcp_atlassian --cov-report=term-missing
  ```

  Resolve failures rather than weakening tests or suppressing errors.

- [x] **Step 2: Verify the exclusion boundary**

  Search the diff and registered tools for issue creation, issue transition,
  sprint membership, backlog move, board issue move, and ranking calls. Confirm
  none were added to the new toolsets.

- [x] **Step 3: Verify the final local state**

  ```bash
  git diff --check
  git status --short --branch
  git diff --stat
  ```

  Confirm only the feature worktree changed and the canonical checkout's
  untracked `.tokensave/` and `jiracloud_api_v3.txt` remain untouched.

- [x] **Step 4: Commit locally**

  ```bash
  git add docs/superpowers src/mcp_atlassian tests scripts
  git commit -m "feat(jira): add workflow administration tools"
  ```

  Do not push or create a pull request. Report the commit, worktree path, test
  results, and the Claude Desktop environment variables needed for the user's
  own Jira Cloud test.
