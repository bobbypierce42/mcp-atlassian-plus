"""Jira Cloud workflow-definition administration operations."""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any, NoReturn, cast
from urllib.parse import parse_qs, urlparse

from mcp_atlassian.models.jira import (
    JiraWorkflowCapabilities,
    JiraWorkflowReadResponse,
    JiraWorkflowUpdateResponse,
    JiraWorkflowValidationResult,
)

from .client import JiraClient
from .workflow_rule_schemas import workflow_rule_schemas


class WorkflowAdministrationMixin(JiraClient):
    """Mixin for official Jira Cloud workflow-definition endpoints."""

    def list_workflows(
        self,
        *,
        workflow_name: str | None = None,
        query_string: str | None = None,
        project_id: str | None = None,
        is_active: bool | None = None,
        scope: str | None = None,
        order_by: str | None = None,
        expand: str | None = None,
        start_at: int = 0,
        max_results: int = 50,
    ) -> dict[str, Any]:
        """List workflows using the paginated Cloud workflow search endpoint."""
        self._require_workflow_cloud()
        if start_at < 0 or max_results < 1:
            raise ValueError(
                "start_at must be non-negative and max_results must be positive"
            )

        params: dict[str, Any] = {
            "startAt": start_at,
            "maxResults": max_results,
        }
        if workflow_name and query_string:
            raise ValueError("Provide only one of workflow_name or query_string")
        if workflow_name:
            params["queryString"] = workflow_name
        elif query_string:
            params["queryString"] = query_string
        if project_id:
            params["projectId"] = project_id
        if is_active is not None:
            params["isActive"] = is_active
        if scope:
            params["scope"] = scope
        if order_by:
            params["orderBy"] = order_by
        if expand:
            params["expand"] = expand

        values: list[dict[str, Any]] = []
        statuses: list[dict[str, Any]] = []
        seen_statuses: set[str] = set()
        seen_tokens: set[str] = set()
        response: dict[str, Any] | None = None
        while True:
            page = self._get_api3("workflows/search", params)
            if not isinstance(page, dict):
                raise ValueError("Jira workflow search response must be an object")
            if response is None:
                response = dict(page)
            page_values = page.get("values", [])
            if not isinstance(page_values, list) or any(
                not isinstance(item, dict) for item in page_values
            ):
                raise ValueError(
                    "Jira workflow search response values must be an array of objects"
                )
            values.extend(page_values)
            page_statuses = page.get("statuses", [])
            if not isinstance(page_statuses, list) or any(
                not isinstance(item, dict) for item in page_statuses
            ):
                raise ValueError(
                    "Jira workflow search response statuses must be an array of objects"
                )
            for status in page_statuses:
                status_id = status.get("id")
                if status_id is None:
                    status_id = status.get("statusReference")
                status_key = (
                    f"id:{status_id}"
                    if status_id is not None
                    else json.dumps(status, sort_keys=True, ensure_ascii=False)
                )
                if status_key not in seen_statuses:
                    seen_statuses.add(status_key)
                    statuses.append(status)
            next_page = page.get("nextPage")
            if len(values) >= max_results:
                values = values[:max_results]
                response["isLast"] = True
                response.pop("nextPage", None)
                break
            if not isinstance(next_page, str) or not next_page:
                response["isLast"] = True
                response.pop("nextPage", None)
                break
            if next_page in seen_tokens:
                raise ValueError("Jira workflow search returned a repeated next page")
            seen_tokens.add(next_page)
            parsed_query = parse_qs(urlparse(next_page).query)
            params = {
                key: query_values[-1]
                for key, query_values in parsed_query.items()
                if query_values
            }

        if response is None:
            raise ValueError("Jira workflow search returned no pages")
        response["values"] = values
        response["statuses"] = statuses
        return response

    def get_workflows(
        self,
        *,
        workflow_ids: list[str] | None = None,
        workflow_names: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve complete workflow graphs by ID or name."""
        self._require_workflow_cloud()
        if bool(workflow_ids) == bool(workflow_names):
            raise ValueError("Provide exactly one of workflow_ids or workflow_names")

        response = self.read_workflow_response(
            workflow_ids=workflow_ids, workflow_names=workflow_names
        )
        return cast(list[dict[str, Any]], response["workflows"])

    def read_workflow_response(
        self,
        *,
        workflow_ids: list[str] | None = None,
        workflow_names: list[str] | None = None,
    ) -> dict[str, Any]:
        """Read the official workflow/status envelope without losing statuses."""
        self._require_workflow_cloud()
        if bool(workflow_ids) == bool(workflow_names):
            raise ValueError("Provide exactly one of workflow_ids or workflow_names")

        payload: dict[str, Any] = {}
        if workflow_ids:
            payload["workflowIds"] = workflow_ids
        if workflow_names:
            payload["workflowNames"] = workflow_names
        response = self._post_api3("workflows", payload)
        if not isinstance(response, dict):
            raise ValueError("Jira workflow bulk-get response must be an object")
        model = JiraWorkflowReadResponse.from_api_response(response)
        result = model.to_simplified_dict()
        if not result["workflows"]:
            raise ValueError("Jira workflow bulk-get response contains no workflows")
        return cast(dict[str, Any], result)

    def get_workflow(
        self,
        *,
        workflow_id: str | None = None,
        workflow_name: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve one complete workflow graph by ID or unique name."""
        workflows = self.get_workflows(
            workflow_ids=[workflow_id] if workflow_id else None,
            workflow_names=[workflow_name] if workflow_name else None,
        )
        if len(workflows) != 1:
            _raise_value_error(f"Expected one workflow, received {len(workflows)}")
        return workflows[0]

    def get_workflow_snapshot(
        self,
        *,
        workflow_id: str | None = None,
        workflow_name: str | None = None,
    ) -> dict[str, Any]:
        """Read one workflow together with its related top-level statuses."""
        response = self.read_workflow_response(
            workflow_ids=[workflow_id] if workflow_id else None,
            workflow_names=[workflow_name] if workflow_name else None,
        )
        workflows = response["workflows"]
        if len(workflows) != 1:
            _raise_value_error(f"Expected one workflow, received {len(workflows)}")
        return {"workflow": workflows[0], "statuses": response["statuses"]}

    def get_workflow_capabilities(
        self,
        *,
        workflow_id: str | None = None,
        project_id: str | None = None,
        issue_type_id: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve Jira's current workflow rule capabilities."""
        self._require_workflow_cloud()
        if workflow_id and (project_id or issue_type_id):
            raise ValueError(
                "Provide workflow_id or the project_id and issue_type_id pair, not both"
            )
        if bool(project_id) != bool(issue_type_id):
            raise ValueError("project_id and issue_type_id must be provided together")
        params = {
            key: value
            for key, value in {
                "workflowId": workflow_id,
                "projectId": project_id,
                "issueTypeId": issue_type_id,
            }.items()
            if value
        }
        response = self._get_api3("workflows/capabilities", params or None)
        if not isinstance(response, dict):
            raise ValueError("Jira workflow capabilities response must be an object")
        capabilities = JiraWorkflowCapabilities.from_api_response(
            response
        ).to_simplified_dict()
        return annotate_workflow_capabilities(capabilities)

    def get_workflow_rule_schemas(
        self, *, rule_keys: list[str] | None = None
    ) -> dict[str, Any]:
        """Return documented native rule parameter schemas without probing Jira."""
        self._require_workflow_cloud()
        return workflow_rule_schemas(rule_keys)

    def list_workflow_versions(self, workflow_id: str) -> dict[str, Any]:
        """List workflow versions retained by Jira's official history API."""
        self._require_workflow_cloud()
        if not workflow_id.strip():
            raise ValueError("workflow_id is required")
        response = self._post_api3("workflow/history/list", {"workflowId": workflow_id})
        if not isinstance(response, dict):
            raise ValueError("Jira workflow history response must be an object")
        return response

    def get_workflow_version(self, workflow_id: str, version: int) -> dict[str, Any]:
        """Read one retained workflow version from Jira's history API."""
        self._require_workflow_cloud()
        if not workflow_id.strip():
            raise ValueError("workflow_id is required")
        if version < 1:
            raise ValueError("version must be positive")
        response = self._post_api3(
            "workflow/history", {"workflowId": workflow_id, "version": version}
        )
        if not isinstance(response, dict):
            raise ValueError("Jira workflow history response must be an object")
        return response

    def restore_workflow_version(self, workflow_id: str, version: int) -> None:
        """Reject restore because Jira exposes no public restore endpoint."""
        del workflow_id, version
        raise ValueError(
            "Workflow version restore is not supported by Jira's public API"
        )

    def preview_workflow(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Preview workflows for a project without applying any change."""
        self._require_preview_payload(payload)
        response = self._post_api3("workflows/preview", payload)
        if not isinstance(response, dict):
            raise ValueError("Jira workflow preview response must be an object")
        return response

    def preview_workflow_update(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Backward-compatible alias for the workflow preview endpoint."""
        return self.preview_workflow(payload)

    def validate_workflow_update(
        self,
        payload: dict[str, Any],
        validation_levels: list[str] | None = None,
    ) -> dict[str, Any]:
        """Validate a workflow update without applying it."""
        payload = normalize_workflow_update_payload(payload)
        self._require_update_payload(payload)
        levels = validation_levels or ["ERROR", "WARNING"]
        envelope = {
            "payload": payload,
            "validationOptions": {"levels": levels},
        }
        response = self._post_api3("workflows/update/validation", envelope)
        if not isinstance(response, dict):
            raise ValueError("Jira workflow validation response must be an object")
        return cast(
            dict[str, Any],
            JiraWorkflowValidationResult.from_api_response(
                response
            ).to_simplified_dict(),
        )

    def apply_workflow_update(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Apply a prevalidated workflow update through Jira Cloud."""
        payload = normalize_workflow_update_payload(payload)
        self._require_update_payload(payload)
        response = self._post_api3_with_metadata("workflows/update", payload)
        return cast(
            dict[str, Any],
            JiraWorkflowUpdateResponse.from_api_response(response).to_simplified_dict(),
        )

    def _require_workflow_cloud(self) -> None:
        """Reject workflow administration on unsupported Jira deployments."""
        if not self.config.is_cloud:
            raise ValueError(
                "Workflow administration currently supports Jira Cloud only"
            )

    def _require_update_payload(self, payload: dict[str, Any]) -> None:
        """Reject incomplete or non-object workflow update candidates."""
        self._require_workflow_cloud()
        if not isinstance(payload, dict):
            raise ValueError("Workflow update payload must be a JSON object")
        missing = {"workflows"} - payload.keys()
        if missing:
            raise ValueError(
                "Workflow update payload is missing required keys: "
                + ", ".join(sorted(missing))
            )
        if "statuses" in payload and not isinstance(payload["statuses"], list):
            raise ValueError("Workflow update payload statuses must be a JSON array")
        workflows = payload["workflows"]
        if not isinstance(workflows, list) or not workflows:
            raise ValueError(
                "Workflow update payload workflows must be a non-empty JSON array"
            )
        validate_workflow_update_payload(payload)

    def _require_preview_payload(self, payload: dict[str, Any]) -> None:
        """Reject incomplete workflow preview requests before network activity."""
        self._require_workflow_cloud()
        if not isinstance(payload, dict):
            raise ValueError("Workflow preview payload must be a JSON object")
        if not payload.get("projectId"):
            raise ValueError("Workflow preview payload requires projectId")


def _validate_workflow_status_update(status: Any, index: int) -> None:
    """Validate one official WorkflowStatusUpdate entry."""
    if not isinstance(status, dict):
        _raise_value_error(f"statuses/{index} must be a JSON object")
    path = f"statuses/{index}"
    has_id = "id" in status
    if has_id:
        _require_nonempty_identifier(status, "id", path)
    else:
        _require_nonempty_string(status, "name", path)
    status_category = status.get("statusCategory")
    allowed_categories = {
        "TODO",
        "IN_PROGRESS",
        "DONE",
        "new",
        "indeterminate",
        "done",
    }
    if status_category not in allowed_categories and (
        not has_id or status_category is not None
    ):
        _raise_value_error(
            f"statuses/{index}/statusCategory must be TODO, IN_PROGRESS, or DONE"
        )
    if "statusReference" in status:
        _require_nonempty_identifier(status, "statusReference", path)
    elif not has_id:
        _raise_value_error(f"{path}/statusReference must be a non-empty string")
    for key in ("name", "description"):
        if key in status and not isinstance(status[key], str):
            _raise_value_error(f"{path}/{key} must be a string")


def _validate_workflow_update(workflow: Any, index: int) -> None:
    """Validate one complete official WorkflowUpdate entry."""
    path = f"workflows/{index}"
    if not isinstance(workflow, dict):
        _raise_value_error(f"{path} must be a JSON object")
    _require_nonempty_string(workflow, "id", path)
    version = workflow.get("version")
    if not isinstance(version, dict):
        _raise_value_error(f"{path}/version must be a JSON object")
    _require_nonempty_string(version, "id", f"{path}/version")
    version_number = version.get("versionNumber")
    if isinstance(version_number, bool) or not isinstance(version_number, int):
        _raise_value_error(f"{path}/version/versionNumber must be an integer")
    for key in ("name", "description"):
        if key in workflow and not isinstance(workflow[key], str):
            _raise_value_error(f"{path}/{key} must be a string")
    for key in ("startPointLayout",):
        if key in workflow and workflow[key] is not None:
            _require_object(workflow[key], f"{path}/{key}")
    for key in ("defaultStatusMappings", "statusMappings"):
        if key in workflow and not isinstance(workflow[key], list):
            _raise_value_error(f"{path}/{key} must be a JSON array")

    statuses = workflow.get("statuses")
    if not isinstance(statuses, list):
        _raise_value_error(f"{path}/statuses must be a JSON array")
    for status_index, status in enumerate(statuses):
        status_path = f"{path}/statuses/{status_index}"
        if not isinstance(status, dict):
            _raise_value_error(f"{status_path} must be a JSON object")
        _require_nonempty_string(status, "statusReference", status_path)
        if "properties" in status and not isinstance(status["properties"], dict):
            _raise_value_error(f"{status_path}/properties must be a JSON object")
        if "layout" in status and status["layout"] is not None:
            _require_object(status["layout"], f"{status_path}/layout")

    transitions = workflow.get("transitions")
    if not isinstance(transitions, list):
        _raise_value_error(f"{path}/transitions must be a JSON array")
    for transition_index, transition in enumerate(transitions):
        _validate_transition_update(
            transition, f"{path}/transitions/{transition_index}"
        )


def _validate_transition_update(transition: Any, path: str) -> None:
    """Validate transition graph and all lossless rule collections."""
    if not isinstance(transition, dict):
        _raise_value_error(f"{path} must be a JSON object")
    for key in ("id", "name", "toStatusReference", "type"):
        _require_nonempty_string(transition, key, path)
    if transition["type"] not in {"INITIAL", "GLOBAL", "DIRECTED"}:
        _raise_value_error(f"{path}/type must be INITIAL, GLOBAL, or DIRECTED")
    for key in ("description", "customIssueEventId"):
        if (
            key in transition
            and transition[key] is not None
            and not isinstance(transition[key], str)
        ):
            _raise_value_error(f"{path}/{key} must be a string")
    if "links" in transition:
        links = transition["links"]
        if not isinstance(links, list):
            _raise_value_error(f"{path}/links must be a JSON array")
        for link_index, link in enumerate(links):
            link_path = f"{path}/links/{link_index}"
            if not isinstance(link, dict):
                _raise_value_error(f"{link_path} must be a JSON object")
            for key in ("fromStatusReference", "toStatusReference"):
                if key in link and not isinstance(link[key], str):
                    _raise_value_error(f"{link_path}/{key} must be a string")
            for key in ("fromPort", "toPort"):
                if key in link and (
                    isinstance(link[key], bool) or not isinstance(link[key], int)
                ):
                    _raise_value_error(f"{link_path}/{key} must be an integer")
    if "properties" in transition and not isinstance(transition["properties"], dict):
        _raise_value_error(f"{path}/properties must be a JSON object")
    for collection in ("actions", "validators", "triggers"):
        if collection not in transition:
            continue
        rules = transition.get(collection)
        if not isinstance(rules, list):
            _raise_value_error(f"{path}/{collection} must be a JSON array")
        for rule_index, rule in enumerate(rules):
            rule_path = f"{path}/{collection}/{rule_index}"
            if collection == "triggers":
                _validate_trigger(rule, rule_path)
            else:
                _validate_rule_configuration(rule, rule_path)
    if "conditions" in transition and transition["conditions"] is not None:
        _validate_condition_group(transition["conditions"], f"{path}/conditions")
    if "transitionScreen" in transition and transition["transitionScreen"] is not None:
        _validate_rule_configuration(
            transition["transitionScreen"], f"{path}/transitionScreen"
        )


def _validate_condition_group(condition_group: Any, path: str) -> None:
    """Validate Jira's nested ConditionGroupUpdate representation."""
    if not isinstance(condition_group, dict):
        _raise_value_error(f"{path} must be a JSON object")
    operation = condition_group.get("operation")
    if operation not in {"ANY", "ALL"}:
        _raise_value_error(f"{path}/operation must be ANY or ALL")
    conditions = condition_group.get("conditions", [])
    if not isinstance(conditions, list):
        _raise_value_error(f"{path}/conditions must be a JSON array")
    for rule_index, rule in enumerate(conditions):
        _validate_rule_configuration(rule, f"{path}/conditions/{rule_index}")
    nested = condition_group.get("conditionGroups", [])
    if not isinstance(nested, list):
        _raise_value_error(f"{path}/conditionGroups must be a JSON array")
    for group_index, group in enumerate(nested):
        _validate_condition_group(group, f"{path}/conditionGroups/{group_index}")


def _validate_rule_configuration(rule: Any, path: str) -> None:
    """Require the official ruleKey identifier and object parameters."""
    if not isinstance(rule, dict):
        _raise_value_error(f"{path} must be a JSON object")
    _require_nonempty_string(rule, "ruleKey", path)
    if "parameters" in rule and not isinstance(rule["parameters"], dict):
        _raise_value_error(f"{path}/parameters must be a JSON object")


def _validate_trigger(trigger: Any, path: str) -> None:
    """Require the official trigger ruleKey and parameters fields."""
    if not isinstance(trigger, dict):
        _raise_value_error(f"{path} must be a JSON object")
    _require_nonempty_string(trigger, "ruleKey", path)
    if not isinstance(trigger.get("parameters"), dict):
        _raise_value_error(f"{path}/parameters must be a JSON object")


def _require_object(value: Any, path: str) -> None:
    """Require a JSON object at a nested payload path."""
    if not isinstance(value, dict):
        _raise_value_error(f"{path} must be a JSON object")


def _require_nonempty_string(value: dict[str, Any], key: str, path: str) -> None:
    """Require a non-empty string property at a payload path."""
    property_value = value.get(key)
    if not isinstance(property_value, str) or not property_value.strip():
        _raise_value_error(f"{path}/{key} must be a non-empty string")


def _require_nonempty_identifier(value: dict[str, Any], key: str, path: str) -> None:
    """Require a non-empty string or numeric Jira identifier."""
    property_value = value.get(key)
    if (
        property_value is None
        or isinstance(property_value, bool)
        or not str(property_value).strip()
    ):
        _raise_value_error(f"{path}/{key} must be a non-empty string")


def _raise_value_error(message: str) -> NoReturn:
    """Raise a value error from a dynamically constructed validation message."""
    raise ValueError(message)


def validate_workflow_update_payload(payload: Any) -> None:
    """Validate a complete official workflow update payload.

    This public helper lets the MCP layer fail closed before it asks Jira for
    capabilities or performs any write. It intentionally validates shape, not
    whether a rule key is available in a particular Jira tenant.
    """
    payload = normalize_workflow_update_payload(payload)
    if not isinstance(payload, dict):
        raise ValueError("Workflow update payload must be a JSON object")
    missing = {"workflows"} - payload.keys()
    if missing:
        raise ValueError(
            "Workflow update payload is missing required keys: "
            + ", ".join(sorted(missing))
        )
    if "statuses" in payload and not isinstance(payload["statuses"], list):
        raise ValueError("Workflow update payload statuses must be a JSON array")
    workflows = payload["workflows"]
    if not isinstance(workflows, list) or not workflows:
        raise ValueError(
            "Workflow update payload workflows must be a non-empty JSON array"
        )
    statuses = payload.get("statuses", [])
    for status_index, status in enumerate(statuses):
        _validate_workflow_status_update(status, status_index)
    for workflow_index, workflow in enumerate(workflows):
        _validate_workflow_update(workflow, workflow_index)


def annotate_workflow_capabilities(capabilities: dict[str, Any]) -> dict[str, Any]:
    """Annotate rule entries with the public API configurability boundary."""
    annotated = deepcopy(capabilities)
    for collection_name in ("systemRules", "connectRules", "forgeRules"):
        entries = annotated.get(collection_name)
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            entry["configurable_via_api"] = not bool(entry.get("createUrl"))
    return annotated


def normalize_workflow_update_payload(payload: Any) -> dict[str, Any]:
    """Normalize status categories and identifiers before Jira validation.

    Existing status entries carrying ``id`` are references. Their optional
    descriptive fields are deliberately not synthesized into the outbound
    payload because doing so turns a reference into a global-status edit.
    """
    if not isinstance(payload, dict):
        raise ValueError("Workflow update payload must be a JSON object")
    normalized = deepcopy(payload)
    statuses = normalized.get("statuses")
    if isinstance(statuses, list):
        for status in statuses:
            if not isinstance(status, dict):
                continue
            if "statusCategory" in status and isinstance(status["statusCategory"], str):
                status["statusCategory"] = {
                    "new": "TODO",
                    "indeterminate": "IN_PROGRESS",
                    "done": "DONE",
                }.get(status["statusCategory"], status["statusCategory"])
            if "id" in status and "statusReference" not in status:
                status["statusReference"] = str(status["id"])

    workflows = normalized.get("workflows")
    if isinstance(workflows, list):
        for workflow in workflows:
            if not isinstance(workflow, dict):
                continue
            graph_statuses = workflow.get("statuses")
            if isinstance(graph_statuses, list):
                for status in graph_statuses:
                    if isinstance(status, dict) and "statusReference" in status:
                        status["statusReference"] = str(status["statusReference"])
            transitions = workflow.get("transitions")
            if not isinstance(transitions, list):
                continue
            for transition in transitions:
                if not isinstance(transition, dict):
                    continue
                for key in ("toStatusReference",):
                    if key in transition:
                        transition[key] = str(transition[key])
                links = transition.get("links")
                if isinstance(links, list):
                    for link in links:
                        if not isinstance(link, dict):
                            continue
                        for key in ("fromStatusReference", "toStatusReference"):
                            if key in link:
                                link[key] = str(link[key])
    return normalized
