"""Jira Cloud workflow-scheme administration operations."""

from __future__ import annotations

import time
from typing import Any, NoReturn
from urllib.parse import urlencode

from mcp_atlassian.models.jira import JiraWorkflowScheme
from mcp_atlassian.utils.urls import path_segment

from .client import JiraClient


class WorkflowSchemeAdministrationMixin(JiraClient):
    """Mixin for official Jira Cloud workflow-scheme endpoints."""

    def read_workflow_schemes(
        self,
        *,
        project_ids: list[str] | None = None,
        workflow_scheme_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Read workflow schemes by project IDs or scheme IDs."""
        self._require_workflow_scheme_cloud()
        if not project_ids and not workflow_scheme_ids:
            raise ValueError("Provide project_ids or workflow_scheme_ids")
        payload: dict[str, Any] = {}
        if project_ids:
            payload["projectIds"] = project_ids
        if workflow_scheme_ids:
            payload["workflowSchemeIds"] = workflow_scheme_ids
        response = self._post_api3("workflowscheme/read", payload)
        if isinstance(response, list):
            schemes = [item for item in response if isinstance(item, dict)]
            return [
                JiraWorkflowScheme.from_api_response(item).to_simplified_dict()
                for item in schemes
            ]
        if isinstance(response, dict) and isinstance(response.get("values"), list):
            schemes = [item for item in response["values"] if isinstance(item, dict)]
            return [
                JiraWorkflowScheme.from_api_response(item).to_simplified_dict()
                for item in schemes
            ]
        raise ValueError("Jira workflow scheme read response must contain schemes")

    def workflow_scheme_update_projection(
        self, scheme: dict[str, Any]
    ) -> dict[str, Any]:
        """Project Jira's nested read shape into the official update shape."""
        if not isinstance(scheme, dict):
            raise ValueError("Workflow scheme must be a JSON object")
        result: dict[str, Any] = {}
        for key in ("name", "description", "version"):
            if key in scheme:
                result[key] = scheme[key]
        if scheme.get("id") is not None:
            result["id"] = str(scheme["id"])

        default_workflow = scheme.get("defaultWorkflow")
        if (
            isinstance(default_workflow, dict)
            and default_workflow.get("id") is not None
        ):
            result["defaultWorkflowId"] = str(default_workflow["id"])
        elif isinstance(default_workflow, str):
            result["defaultWorkflowId"] = default_workflow
        elif scheme.get("defaultWorkflowId") is not None:
            result["defaultWorkflowId"] = scheme["defaultWorkflowId"]

        mappings = scheme.get("workflowsForIssueTypes")
        if isinstance(mappings, list):
            result["workflowsForIssueTypes"] = [
                _workflow_scheme_mapping_projection(mapping, index)
                for index, mapping in enumerate(mappings)
            ]

        for key in ("statusMappingsByIssueTypeOverride", "statusMappingsByWorkflows"):
            if key in scheme:
                result[key] = scheme[key]
        return result

    def get_workflow_scheme_project_associations(
        self, project_ids: list[str]
    ) -> dict[str, Any]:
        """Read workflow-scheme associations for the requested projects."""
        self._require_workflow_scheme_cloud()
        normalized_project_ids = [str(project_id).strip() for project_id in project_ids]
        if not normalized_project_ids or any(
            not project_id for project_id in normalized_project_ids
        ):
            raise ValueError("project_ids must not be empty")
        query = urlencode(
            [("projectId", project_id) for project_id in normalized_project_ids]
        )
        response = self._get_api3(f"workflowscheme/project?{query}")
        if not isinstance(response, dict):
            raise ValueError(
                "Jira workflow scheme association response must be an object"
            )
        return response

    def assign_workflow_scheme_to_project(
        self, project_id: str, workflow_scheme_id: str
    ) -> Any:
        """Assign a workflow scheme to a classic project through the official API."""
        self._require_workflow_scheme_cloud()
        if not project_id or not workflow_scheme_id:
            raise ValueError("project_id and workflow_scheme_id are required")
        return self._put_api3(
            "workflowscheme/project",
            {"projectId": project_id, "workflowSchemeId": workflow_scheme_id},
        )

    def update_workflow_scheme(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Apply a versioned, immediate Cloud workflow-scheme update."""
        self._require_scheme_update_payload(payload)
        response = self._post_api3_with_metadata("workflowscheme/update", payload)
        if not isinstance(response, dict):
            raise ValueError("Jira workflow scheme update response must be an object")
        return response

    def get_required_workflow_scheme_mappings(
        self, payload: dict[str, Any]
    ) -> dict[str, Any]:
        """Calculate status migrations required by a scheme change."""
        self._require_scheme_mapping_payload(payload)
        response = self._post_api3("workflowscheme/update/mappings", payload)
        if not isinstance(response, dict):
            raise ValueError(
                "Jira required workflow scheme mappings response must be an object"
            )
        return response

    def get_task(self, task_id: str) -> dict[str, Any]:
        """Read an official Jira asynchronous task status."""
        self._require_workflow_scheme_cloud()
        if not task_id:
            raise ValueError("task_id is required")
        response = self._get_api3(f"task/{path_segment(task_id)}")
        if not isinstance(response, dict):
            raise ValueError("Jira task response must be an object")
        return response

    def wait_for_task(
        self,
        task_id: str,
        *,
        max_polls: int = 15,
        poll_interval_seconds: float = 1.0,
    ) -> dict[str, Any]:
        """Poll a Jira task with a bounded timeout and fail closed."""
        if max_polls < 1 or poll_interval_seconds < 0:
            raise ValueError(
                "max_polls must be positive and poll interval non-negative"
            )
        for attempt in range(max_polls):
            task = self.get_task(task_id)
            status = str(task.get("status", "")).upper()
            if status in {"COMPLETE", "COMPLETED", "SUCCESS", "SUCCEEDED"}:
                return task
            if status in {
                "FAILED",
                "ERROR",
                "CANCELLED",
                "CANCELED",
                "CANCEL_REQUESTED",
                "DEAD",
            }:
                _raise_value_error(f"Jira task {task_id} failed: {task}")
            if attempt < max_polls - 1:
                time.sleep(poll_interval_seconds)
        _raise_timeout_error(f"Jira task {task_id} did not complete before timeout")

    def create_workflow_scheme_draft(self, scheme_id: str) -> dict[str, Any]:
        """Create a draft copy of an active workflow scheme."""
        self._require_workflow_scheme_cloud()
        if not scheme_id:
            raise ValueError("scheme_id is required")
        encoded_scheme_id = path_segment(scheme_id)
        response = self._post_api3(
            f"workflowscheme/{encoded_scheme_id}/createdraft", {}
        )
        if not isinstance(response, dict):
            raise ValueError("Jira workflow scheme draft response must be an object")
        return response

    def get_workflow_scheme_draft(self, scheme_id: str) -> dict[str, Any]:
        """Read an existing workflow scheme draft."""
        self._require_workflow_scheme_cloud()
        if not scheme_id:
            raise ValueError("scheme_id is required")
        encoded_scheme_id = path_segment(scheme_id)
        response = self._get_api3(f"workflowscheme/{encoded_scheme_id}/draft")
        if not isinstance(response, dict):
            raise ValueError("Jira workflow scheme draft response must be an object")
        return response

    def update_workflow_scheme_draft(
        self, scheme_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        """Update a classic workflow scheme draft without publishing it."""
        self._require_workflow_scheme_cloud()
        if not scheme_id:
            raise ValueError("scheme_id is required")
        validate_workflow_scheme_draft_payload(payload)
        encoded_scheme_id = path_segment(scheme_id)
        response = self._put_api3(f"workflowscheme/{encoded_scheme_id}/draft", payload)
        if not isinstance(response, dict):
            raise ValueError("Jira workflow scheme draft response must be an object")
        return response

    def publish_workflow_scheme_draft(
        self,
        scheme_id: str,
        mapping_options: dict[str, Any],
        *,
        validate_only: bool = False,
    ) -> dict[str, Any]:
        """Publish a draft workflow scheme with explicit mapping options."""
        self._require_workflow_scheme_cloud()
        if not scheme_id:
            raise ValueError("scheme_id is required")
        if not isinstance(mapping_options, dict):
            raise ValueError("mapping_options must be a JSON object")
        if not isinstance(mapping_options.get("statusMappings"), list):
            raise ValueError("mapping_options.statusMappings must be a JSON array")
        params = {"validateOnly": True} if validate_only else None
        encoded_scheme_id = path_segment(scheme_id)
        response = self._post_api3_with_metadata(
            f"workflowscheme/{encoded_scheme_id}/draft/publish",
            mapping_options,
            params=params,
        )
        if not isinstance(response, dict):
            raise ValueError(
                "Jira workflow scheme draft publish response must be an object"
            )
        if validate_only:
            response["validateOnly"] = True
        return response

    def _require_workflow_scheme_cloud(self) -> None:
        """Reject workflow-scheme administration on unsupported deployments."""
        if not self.config.is_cloud:
            raise ValueError(
                "Workflow scheme administration currently supports Jira Cloud only"
            )

    def _require_scheme_update_payload(self, payload: dict[str, Any]) -> None:
        """Reject incomplete scheme updates before network activity."""
        self._require_workflow_scheme_cloud()
        validate_workflow_scheme_update_payload(payload)

    def _require_scheme_mapping_payload(self, payload: dict[str, Any]) -> None:
        """Validate the required-mappings request shape."""
        self._require_workflow_scheme_cloud()
        if not isinstance(payload, dict):
            raise ValueError("Workflow scheme mappings payload must be an object")
        for key in ("id", "workflowsForIssueTypes"):
            if key not in payload:
                _raise_value_error(f"Workflow scheme mappings payload requires {key}")
        if not isinstance(payload["id"], str) or not payload["id"]:
            raise ValueError("Workflow scheme mappings payload id is required")
        if not isinstance(payload["workflowsForIssueTypes"], list):
            raise ValueError(
                "Workflow scheme mappings payload workflowsForIssueTypes must be "
                "an array"
            )
        if "defaultWorkflowId" in payload and (
            not isinstance(payload["defaultWorkflowId"], str)
            or not payload["defaultWorkflowId"]
        ):
            raise ValueError(
                "Workflow scheme mappings payload defaultWorkflowId must be "
                "a non-empty string"
            )
        for index, mapping in enumerate(payload["workflowsForIssueTypes"]):
            _workflow_scheme_mapping_projection(mapping, index)


def validate_workflow_scheme_update_payload(payload: Any) -> None:
    """Validate the official versioned workflow-scheme update body."""
    if not isinstance(payload, dict):
        raise ValueError("Workflow scheme update payload must be a JSON object")
    missing = {"description", "id", "name", "version"} - payload.keys()
    if missing:
        raise ValueError(
            "Workflow scheme update payload is missing required keys: "
            + ", ".join(sorted(missing))
        )
    if not isinstance(payload["id"], str) or not payload["id"]:
        raise ValueError("Workflow scheme update payload id is required")
    if not isinstance(payload["name"], str) or not payload["name"]:
        raise ValueError("Workflow scheme update payload name is required")
    if not isinstance(payload["description"], str):
        raise ValueError("Workflow scheme update payload description must be a string")
    version = payload["version"]
    if not isinstance(version, dict):
        raise ValueError("Workflow scheme update payload version must be an object")
    if not isinstance(version.get("id"), str) or not version["id"]:
        raise ValueError("Workflow scheme update payload version.id is required")
    if isinstance(version.get("versionNumber"), bool) or not isinstance(
        version.get("versionNumber"), int
    ):
        raise ValueError(
            "Workflow scheme update payload version.versionNumber must be an integer"
        )
    if "defaultWorkflowId" in payload and (
        not isinstance(payload["defaultWorkflowId"], str)
        or not payload["defaultWorkflowId"]
    ):
        raise ValueError(
            "Workflow scheme update payload defaultWorkflowId must be a string"
        )
    mappings = payload.get("workflowsForIssueTypes")
    if not isinstance(mappings, list):
        raise ValueError(
            "Workflow scheme update payload workflowsForIssueTypes must be an array"
        )
    for index, mapping in enumerate(mappings):
        _workflow_scheme_mapping_projection(mapping, index)
    for key in ("statusMappingsByIssueTypeOverride", "statusMappingsByWorkflows"):
        if key in payload and not isinstance(payload[key], list):
            message = f"Workflow scheme update payload {key} must be an array"
            raise ValueError(message)


def validate_workflow_scheme_draft_payload(payload: Any) -> None:
    """Validate the official draft workflow-scheme update body."""
    if not isinstance(payload, dict):
        raise ValueError("Workflow scheme draft payload must be a JSON object")
    if not payload:
        raise ValueError("Workflow scheme draft payload must not be empty")
    allowed_keys = {
        "defaultWorkflow",
        "description",
        "issueTypeMappings",
        "name",
        "updateDraftIfNeeded",
    }
    unsupported = sorted(set(payload) - allowed_keys)
    if unsupported:
        raise ValueError(
            "Workflow scheme draft payload contains unsupported keys: "
            + ", ".join(unsupported)
        )
    for key in ("defaultWorkflow", "description", "name"):
        if key in payload and not isinstance(payload[key], str):
            message = f"Workflow scheme draft payload {key} must be a string"
            raise ValueError(message)
    mappings = payload.get("issueTypeMappings")
    if mappings is not None:
        if not isinstance(mappings, dict):
            raise ValueError(
                "Workflow scheme draft payload issueTypeMappings must be an object"
            )
        if any(
            not isinstance(issue_type, str)
            or not issue_type
            or not isinstance(workflow, str)
            or not workflow
            for issue_type, workflow in mappings.items()
        ):
            raise ValueError(
                "Workflow scheme draft payload issueTypeMappings must map "
                "non-empty strings to non-empty strings"
            )
    if "updateDraftIfNeeded" in payload and not isinstance(
        payload["updateDraftIfNeeded"], bool
    ):
        raise ValueError(
            "Workflow scheme draft payload updateDraftIfNeeded must be a boolean"
        )


def _workflow_scheme_mapping_projection(mapping: Any, index: int) -> dict[str, Any]:
    """Normalize one nested read mapping or validate one update mapping."""
    path = f"workflowsForIssueTypes/{index}"
    if not isinstance(mapping, dict):
        _raise_value_error(f"{path} must be a JSON object")
    issue_type_ids = mapping.get("issueTypeIds")
    if not isinstance(issue_type_ids, list) or any(
        not isinstance(item, str) or not item for item in issue_type_ids
    ):
        _raise_value_error(f"{path}/issueTypeIds must be an array of non-empty strings")
    workflow = mapping.get("workflow")
    if isinstance(workflow, dict):
        workflow_id = workflow.get("id")
    else:
        workflow_id = mapping.get("workflowId")
    if not isinstance(workflow_id, str) or not workflow_id:
        _raise_value_error(f"{path}/workflowId must be a non-empty string")
    return {"issueTypeIds": issue_type_ids, "workflowId": workflow_id}


def _raise_value_error(message: str) -> NoReturn:
    """Raise a value error from a dynamically constructed validation message."""
    raise ValueError(message)


def _raise_timeout_error(message: str) -> NoReturn:
    """Raise a timeout error from a dynamically constructed message."""
    raise TimeoutError(message)
