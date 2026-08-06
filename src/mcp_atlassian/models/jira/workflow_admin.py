"""Lossless Jira workflow administration models."""

from typing import Any, TypeVar

from pydantic import ConfigDict, Field

from ..base import ApiModel

TWorkflowModel = TypeVar("TWorkflowModel", bound="_LosslessWorkflowModel")


class _LosslessWorkflowModel(ApiModel):
    """Base model that retains fields added by Jira or installed apps."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    @classmethod
    def _validate_response(
        cls: type[TWorkflowModel], data: dict[str, Any]
    ) -> TWorkflowModel:
        """Validate a dictionary without dropping unknown response fields."""
        if not isinstance(data, dict):
            raise TypeError("Jira workflow responses must be JSON objects")
        return cls.model_validate(data)

    def to_simplified_dict(self) -> dict[str, Any]:
        """Return the complete API-shaped representation."""
        return self.model_dump(
            mode="json", by_alias=True, exclude_none=False, exclude_unset=True
        )


class JiraWorkflowDefinition(_LosslessWorkflowModel):
    """A complete Jira workflow graph returned by the Cloud workflow API."""

    id: str | None = None
    name: str | None = None
    description: str | None = None
    version: dict[str, Any] | None = None
    statuses: list[dict[str, Any]] | None = None
    transitions: list[dict[str, Any]] | None = None
    scope: dict[str, Any] | None = None
    projects: list[dict[str, Any]] | None = None
    operations: dict[str, Any] | None = None
    has_draft_workflow: bool | None = Field(default=None, alias="hasDraftWorkflow")

    @classmethod
    def from_api_response(
        cls, data: dict[str, Any], **kwargs: Any
    ) -> "JiraWorkflowDefinition":
        """Create a complete workflow model from an API response."""
        return cls._validate_response(data)


class JiraWorkflowReadResponse(_LosslessWorkflowModel):
    """Official bulk-read envelope containing workflows and related statuses."""

    statuses: list[dict[str, Any]] = Field(default_factory=list)
    workflows: list[dict[str, Any]] = Field(default_factory=list)

    def to_simplified_dict(self) -> dict[str, Any]:
        """Return the complete workflow envelope, including empty collections."""
        return self.model_dump(mode="json", by_alias=True, exclude_none=False)

    @classmethod
    def from_api_response(
        cls, data: dict[str, Any], **kwargs: Any
    ) -> "JiraWorkflowReadResponse":
        """Create a bulk workflow read model without dropping fields."""
        return cls._validate_response(data)


class JiraWorkflowCapabilities(_LosslessWorkflowModel):
    """Workflow rule capabilities exposed by Jira Cloud."""

    scope: dict[str, Any] | None = None
    project_types: list[str] | None = Field(default=None, alias="projectTypes")
    rules: dict[str, Any] | None = None

    @classmethod
    def from_api_response(
        cls, data: dict[str, Any], **kwargs: Any
    ) -> "JiraWorkflowCapabilities":
        """Create a capabilities model from an API response."""
        return cls._validate_response(data)


class JiraWorkflowValidationResult(_LosslessWorkflowModel):
    """Result returned by Jira's workflow update validation endpoint."""

    valid: bool | None = None
    errors: list[Any] | None = None
    warnings: list[Any] | None = None

    @classmethod
    def from_api_response(
        cls, data: dict[str, Any], **kwargs: Any
    ) -> "JiraWorkflowValidationResult":
        """Create a validation result from an API response."""
        return cls._validate_response(data)


class JiraWorkflowUpdateResponse(_LosslessWorkflowModel):
    """Response returned by the workflow update endpoint."""

    statuses: list[dict[str, Any]] | None = None
    workflows: list[dict[str, Any]] | None = None
    task_id: str | None = Field(default=None, alias="taskId")

    @classmethod
    def from_api_response(
        cls, data: dict[str, Any], **kwargs: Any
    ) -> "JiraWorkflowUpdateResponse":
        """Create a workflow update response model."""
        return cls._validate_response(data)
