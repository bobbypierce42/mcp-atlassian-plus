"""Official Jira Cloud project-administration operations."""

from __future__ import annotations

from typing import Any

from mcp_atlassian.utils.urls import path_segment

from .client import JiraClient


class ProjectAdministrationMixin(JiraClient):
    """Mixin for project setup inspection and supported project writes."""

    def get_project_administration(
        self, project_id_or_key: str, *, expand: str | None = None
    ) -> dict[str, Any]:
        """Retrieve project metadata using the official Cloud v3 endpoint."""
        self._require_project_cloud()
        params = {"expand": expand} if expand else None
        return self._require_project_object(
            self._get_api3(f"project/{self._identifier(project_id_or_key)}", params),
            "project response",
        )

    def get_project_features(self, project_id_or_key: str) -> dict[str, Any]:
        """Retrieve Jira Software project feature states."""
        self._require_project_cloud()
        return self._require_project_object(
            self._get_api3(f"project/{self._identifier(project_id_or_key)}/features"),
            "project features response",
        )

    def get_project_statuses(self, project_id_or_key: str) -> Any:
        """Retrieve status mappings exposed for a project."""
        self._require_project_cloud()
        return self._get_api3(f"project/{self._identifier(project_id_or_key)}/statuses")

    def set_project_feature_state(
        self, project_id_or_key: str, feature_key: str, state: str
    ) -> dict[str, Any]:
        """Set one Jira Software project feature state."""
        self._require_project_cloud()
        normalized_state = state.upper()
        if normalized_state not in {"ENABLED", "DISABLED"}:
            raise ValueError("state must be ENABLED or DISABLED")
        if not feature_key.strip():
            raise ValueError("feature_key is required")
        return self._require_project_object(
            self._put_api3(
                "project/"
                f"{self._identifier(project_id_or_key)}/features/"
                f"{path_segment(feature_key)}",
                {"state": normalized_state},
            ),
            "project feature update response",
        )

    def get_project_property_keys(self, project_id_or_key: str) -> dict[str, Any]:
        """Retrieve custom project property keys."""
        self._require_project_cloud()
        return self._require_project_object(
            self._get_api3(f"project/{self._identifier(project_id_or_key)}/properties"),
            "project property keys response",
        )

    def get_project_property(
        self, project_id_or_key: str, property_key: str
    ) -> dict[str, Any]:
        """Retrieve one custom project property."""
        self._require_project_cloud()
        self._require_project_property_key(property_key)
        return self._require_project_object(
            self._get_api3(
                f"project/{self._identifier(project_id_or_key)}/properties/"
                f"{path_segment(property_key)}"
            ),
            "project property response",
        )

    def set_project_property(
        self, project_id_or_key: str, property_key: str, value: Any
    ) -> Any:
        """Set one custom project property using Jira's typed endpoint."""
        self._require_project_cloud()
        self._require_project_property_key(property_key)
        return self._put_api3(
            "project/"
            f"{self._identifier(project_id_or_key)}/properties/"
            f"{path_segment(property_key)}",
            value,
        )

    def delete_project_property(self, project_id_or_key: str, property_key: str) -> Any:
        """Delete one custom project property."""
        self._require_project_cloud()
        self._require_project_property_key(property_key)
        return self._delete_api3(
            "project/"
            f"{self._identifier(project_id_or_key)}/properties/"
            f"{path_segment(property_key)}"
        )

    def _require_project_cloud(self) -> None:
        """Reject project administration on unsupported deployments."""
        if not self.config.is_cloud:
            raise ValueError(
                "Project administration currently supports Jira Cloud only"
            )

    @staticmethod
    def _identifier(value: str) -> str:
        """Quote a project identifier as one path segment."""
        if not value.strip():
            raise ValueError("project_id_or_key is required")
        return path_segment(value)

    @staticmethod
    def _require_project_object(response: Any, description: str) -> dict[str, Any]:
        """Require an object response without hiding HTTP errors."""
        if not isinstance(response, dict):
            message = f"Jira {description} must be an object"
            raise ValueError(message)
        return response

    @staticmethod
    def _require_project_property_key(property_key: str) -> None:
        """Reject empty property keys before network activity."""
        if not property_key.strip():
            raise ValueError("property_key is required")
