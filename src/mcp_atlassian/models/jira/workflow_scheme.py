"""Lossless Jira workflow scheme administration models."""

from typing import Any

from pydantic import Field

from .workflow_admin import _LosslessWorkflowModel


class JiraWorkflowScheme(_LosslessWorkflowModel):
    """A Jira workflow scheme and its workflow mappings."""

    id: str | int | None = None
    name: str | None = None
    description: str | None = None
    draft: bool | None = None
    default_workflow: dict[str, Any] | str | None = Field(
        default=None, alias="defaultWorkflow"
    )
    issue_type_mappings: dict[str, Any] | None = Field(
        default=None, alias="issueTypeMappings"
    )
    workflows_for_issue_types: list[dict[str, Any]] | None = Field(
        default=None, alias="workflowsForIssueTypes"
    )
    status_mappings_by_issue_type_override: list[dict[str, Any]] | None = Field(
        default=None, alias="statusMappingsByIssueTypeOverride"
    )
    status_mappings_by_workflows: list[dict[str, Any]] | None = Field(
        default=None, alias="statusMappingsByWorkflows"
    )
    version: dict[str, Any] | None = None
    scope: dict[str, Any] | None = None
    task_id: str | None = Field(default=None, alias="taskId")

    @classmethod
    def from_api_response(
        cls, data: dict[str, Any], **kwargs: Any
    ) -> "JiraWorkflowScheme":
        """Create a workflow scheme model from an API response."""
        return cls._validate_response(data)
