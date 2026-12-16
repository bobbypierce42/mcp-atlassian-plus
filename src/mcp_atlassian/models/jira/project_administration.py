"""Lossless Jira Cloud project-administration models."""

from typing import Any

from pydantic import ConfigDict

from ..base import ApiModel


class _LosslessProjectModel(ApiModel):
    """Retain project fields added by Jira or installed apps."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    @classmethod
    def _validate_response(cls, data: dict[str, Any]) -> Any:
        """Validate an object response without dropping unknown fields."""
        if not isinstance(data, dict):
            raise TypeError("Jira project responses must be JSON objects")
        return cls.model_validate(data)

    def to_simplified_dict(self) -> dict[str, Any]:
        """Return the complete API-shaped representation."""
        return self.model_dump(
            mode="json", by_alias=True, exclude_none=False, exclude_unset=True
        )


class JiraProjectAdministration(_LosslessProjectModel):
    """Project metadata used by the administration toolset."""

    id: str | int | None = None
    key: str | None = None
    name: str | None = None

    @classmethod
    def from_api_response(
        cls, data: dict[str, Any], **kwargs: Any
    ) -> "JiraProjectAdministration":
        """Create a project model from an API response."""
        return cls._validate_response(data)


class JiraProjectFeatures(_LosslessProjectModel):
    """Project feature states returned by Jira Cloud."""

    features: list[dict[str, Any]] | None = None

    @classmethod
    def from_api_response(
        cls, data: dict[str, Any], **kwargs: Any
    ) -> "JiraProjectFeatures":
        """Create a project features model from an API response."""
        return cls._validate_response(data)
