"""Official Jira Cloud board-settings operations."""

from __future__ import annotations

import json
from typing import Any

from mcp_atlassian.utils.urls import path_segment

from .client import JiraClient
from .scope import allowed_project_keys, board_in_scope


class BoardSettingsMixin(JiraClient):
    """Mixin for read-only board inspection and supported board writes."""

    def list_board_settings(
        self,
        *,
        board_name: str | None = None,
        project_key_or_id: str | None = None,
        board_type: str | None = None,
        start_at: int = 0,
        max_results: int = 50,
    ) -> dict[str, Any]:
        """List visible Jira Software Cloud boards."""
        self._require_board_cloud()
        if start_at < 0 or max_results < 1:
            raise ValueError(
                "start_at must be non-negative and max_results must be positive"
            )
        params: dict[str, Any] = {"startAt": start_at, "maxResults": max_results}
        if board_name:
            params["name"] = board_name
        if project_key_or_id:
            params["projectKeyOrId"] = project_key_or_id
        if board_type:
            params["type"] = board_type
        result = self._require_board_object(
            self._get_agile("board", params), "board search response"
        )
        allowed = allowed_project_keys(self.config)
        if allowed is not None:
            # Hide boards outside JIRA_PROJECTS_FILTER, as get_all_agile_boards does.
            values = result.get("values")
            if isinstance(values, list):
                result = {
                    **result,
                    "values": [
                        board
                        for board in values
                        if isinstance(board, dict)
                        and board_in_scope(self.jira, board, allowed)
                    ],
                }
        return result

    def get_board(self, board_id: int) -> dict[str, Any]:
        """Retrieve one board by ID."""
        self._require_board_cloud()
        return self._require_board_object(
            self._get_agile(f"board/{board_id}"), "board response"
        )

    def get_board_configuration(self, board_id: int) -> dict[str, Any]:
        """Retrieve native board columns, constraints, estimation, and ranking."""
        self._require_board_cloud()
        return self._require_board_object(
            self._get_agile(f"board/{board_id}/configuration"),
            "board configuration response",
        )

    def get_board_features(self, board_id: int) -> dict[str, Any]:
        """Retrieve the feature states supported by a board."""
        self._require_board_cloud()
        return self._require_board_object(
            self._get_agile(f"board/{board_id}/features"),
            "board features response",
        )

    def get_board_projects(
        self,
        board_id: int,
        *,
        full: bool = False,
        start_at: int = 0,
        max_results: int = 50,
    ) -> dict[str, Any]:
        """Retrieve projects associated with a board."""
        self._require_board_cloud()
        if start_at < 0 or max_results < 1:
            raise ValueError(
                "start_at must be non-negative and max_results must be positive"
            )
        if full and (start_at != 0 or max_results != 50):
            raise ValueError(
                "board/project/full does not support start_at or max_results"
            )
        resource = (
            f"board/{board_id}/project/full" if full else f"board/{board_id}/project"
        )
        params = None if full else {"startAt": start_at, "maxResults": max_results}
        return self._require_board_object(
            self._get_agile(resource, params), "board projects response"
        )

    def get_board_property_keys(self, board_id: int) -> dict[str, Any]:
        """Retrieve custom property keys stored on a board."""
        self._require_board_cloud()
        return self._require_board_object(
            self._get_agile(f"board/{board_id}/properties"),
            "board property keys response",
        )

    def get_board_property(self, board_id: int, property_key: str) -> dict[str, Any]:
        """Retrieve one custom board property."""
        self._require_board_cloud()
        self._require_board_property_key(property_key)
        return self._require_board_object(
            self._get_agile(
                f"board/{board_id}/properties/{path_segment(property_key)}"
            ),
            "board property response",
        )

    def get_board_quick_filters(
        self,
        board_id: int,
        *,
        start_at: int = 0,
        max_results: int = 50,
    ) -> dict[str, Any]:
        """Retrieve board quick-filter definitions for inspection."""
        self._require_board_cloud()
        if start_at < 0 or max_results < 1:
            raise ValueError(
                "start_at must be non-negative and max_results must be positive"
            )
        return self._require_board_object(
            self._get_agile(
                f"board/{board_id}/quickfilter",
                {"startAt": start_at, "maxResults": max_results},
            ),
            "board quick-filter response",
        )

    def toggle_board_feature(
        self, board_id: int, feature: str, *, enabling: bool
    ) -> dict[str, Any]:
        """Toggle an officially supported board feature."""
        self._require_board_cloud()
        if not feature.strip():
            raise ValueError("feature is required")
        return self._require_board_object(
            self._put_agile(
                f"board/{board_id}/features",
                {"boardId": board_id, "feature": feature, "enabling": enabling},
            ),
            "board feature update response",
        )

    def set_board_property(self, board_id: int, property_key: str, value: Any) -> Any:
        """Set one custom board property using Jira's typed endpoint."""
        self._require_board_cloud()
        self._require_board_property_key(property_key)
        if value is None:
            raise ValueError("Board property values must not be null")
        try:
            serialized_value = json.dumps(value).encode("utf-8")
        except TypeError as exc:
            raise ValueError("Board property values must be JSON serializable") from exc
        if len(serialized_value) > 32768:
            raise ValueError("Board property values must not exceed 32768 bytes")
        return self._put_agile(
            f"board/{board_id}/properties/{path_segment(property_key)}", value
        )

    def delete_board_property(self, board_id: int, property_key: str) -> Any:
        """Delete one custom board property."""
        self._require_board_cloud()
        self._require_board_property_key(property_key)
        return self._delete_agile(
            f"board/{board_id}/properties/{path_segment(property_key)}"
        )

    def _require_board_cloud(self) -> None:
        """Reject board administration on unsupported deployments."""
        if not self.config.is_cloud:
            raise ValueError(
                "Board settings administration currently supports Jira Cloud only"
            )

    @staticmethod
    def _require_board_object(response: Any, description: str) -> dict[str, Any]:
        """Require an object response without hiding HTTP errors."""
        if not isinstance(response, dict):
            message = f"Jira {description} must be an object"
            raise ValueError(message)
        return response

    @staticmethod
    def _require_board_property_key(property_key: str) -> None:
        """Reject empty board property keys before network activity."""
        if not property_key.strip():
            raise ValueError("property_key is required")
