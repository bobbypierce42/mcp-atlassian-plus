"""Lossless Jira Cloud status-administration models."""

from typing import Any, TypeVar

from pydantic import ConfigDict, Field

from ..base import ApiModel

TStatusModel = TypeVar("TStatusModel", bound="_LosslessStatusModel")


class _LosslessStatusModel(ApiModel):
    """Base model that preserves fields added by Jira or installed apps."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    @classmethod
    def _validate_response(
        cls: type[TStatusModel], data: dict[str, Any]
    ) -> TStatusModel:
        """Validate a status response without dropping unknown fields."""
        if not isinstance(data, dict):
            raise TypeError("Jira status responses must be JSON objects")
        return cls.model_validate(data)

    def to_simplified_dict(self) -> dict[str, Any]:
        """Return the complete API-shaped representation."""
        return self.model_dump(
            mode="json", by_alias=True, exclude_none=False, exclude_unset=True
        )


class JiraStatusDefinition(_LosslessStatusModel):
    """A status definition returned by Jira's administrative status API."""

    id: str | None = None
    name: str | None = None
    description: str | None = None
    icon_url: str | None = Field(default=None, alias="iconUrl")
    self_url: str | None = Field(default=None, alias="self")
    scope: Any = None
    status_category: Any = Field(default=None, alias="statusCategory")

    @classmethod
    def from_api_response(
        cls, data: dict[str, Any], **kwargs: Any
    ) -> "JiraStatusDefinition":
        """Create a status definition while preserving its ID as a string."""
        payload = dict(data)
        if payload.get("id") is not None:
            payload["id"] = str(payload["id"])
        return cls._validate_response(payload)


class JiraStatusSearchPage(_LosslessStatusModel):
    """A page returned by Jira's paginated status search endpoint."""

    start_at: int | None = Field(default=None, alias="startAt")
    max_results: int | None = Field(default=None, alias="maxResults")
    total: int | None = None
    is_last: bool | None = Field(default=None, alias="isLast")
    next_page: str | None = Field(default=None, alias="nextPage")
    self_url: str | None = Field(default=None, alias="self")
    values: list[JiraStatusDefinition] = Field(default_factory=list)

    @classmethod
    def from_api_response(
        cls, data: dict[str, Any], **kwargs: Any
    ) -> "JiraStatusSearchPage":
        """Create a status page and normalize numeric IDs to strings."""
        payload = dict(data)
        values = payload.get("values")
        if values is not None:
            if not isinstance(values, list):
                raise TypeError("Jira status page values must be a JSON array")
            normalized_values: list[dict[str, Any]] = []
            for value in values:
                if not isinstance(value, dict):
                    raise TypeError("Jira status page values must be objects")
                normalized = dict(value)
                if normalized.get("id") is not None:
                    normalized["id"] = str(normalized["id"])
                normalized_values.append(normalized)
            payload["values"] = normalized_values
        return cls._validate_response(payload)
