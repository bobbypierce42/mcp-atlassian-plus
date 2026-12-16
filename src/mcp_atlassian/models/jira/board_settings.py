"""Lossless Jira Cloud board-settings models."""

from typing import Any

from pydantic import ConfigDict

from ..base import ApiModel


class _LosslessBoardModel(ApiModel):
    """Retain board fields added by Jira Software or installed apps."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    @classmethod
    def _validate_response(cls, data: dict[str, Any]) -> Any:
        """Validate an object response without dropping unknown fields."""
        if not isinstance(data, dict):
            raise TypeError("Jira board responses must be JSON objects")
        return cls.model_validate(data)

    def to_simplified_dict(self) -> dict[str, Any]:
        """Return the complete API-shaped representation."""
        return self.model_dump(
            mode="json", by_alias=True, exclude_none=False, exclude_unset=True
        )


class JiraBoardSettings(_LosslessBoardModel):
    """A board returned by the Jira Software Agile API."""

    id: int | str | None = None
    name: str | None = None
    type: str | None = None

    @classmethod
    def from_api_response(
        cls, data: dict[str, Any], **kwargs: Any
    ) -> "JiraBoardSettings":
        """Create a board model from an API response."""
        return cls._validate_response(data)


class JiraBoardConfiguration(_LosslessBoardModel):
    """Native board column, estimation, and ranking configuration."""

    id: int | str | None = None
    name: str | None = None

    @classmethod
    def from_api_response(
        cls, data: dict[str, Any], **kwargs: Any
    ) -> "JiraBoardConfiguration":
        """Create a board configuration model from an API response."""
        return cls._validate_response(data)


class JiraBoardFeatures(_LosslessBoardModel):
    """Feature states returned by the board features endpoint."""

    features: list[dict[str, Any]] | None = None

    @classmethod
    def from_api_response(
        cls, data: dict[str, Any], **kwargs: Any
    ) -> "JiraBoardFeatures":
        """Create a board features model from an API response."""
        return cls._validate_response(data)
