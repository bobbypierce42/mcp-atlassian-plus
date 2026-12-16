"""Tests for official Jira Cloud board-settings operations."""

from unittest.mock import MagicMock

import pytest

from mcp_atlassian.jira import JiraConfig
from mcp_atlassian.jira.board_settings import BoardSettingsMixin


@pytest.fixture
def board_mixin() -> BoardSettingsMixin:
    """Create a board-settings mixin with a mocked Jira transport."""
    config = MagicMock(spec=JiraConfig)
    config.url = "https://test.atlassian.net"
    config.auth_type = "pat"
    config.is_cloud = True
    mixin = BoardSettingsMixin(config=config)
    mixin.jira = MagicMock()
    mixin.jira.resource_url.side_effect = lambda resource, api_root, api_version: (
        f"https://test.atlassian.net/{api_root}/{api_version}/{resource}"
    )
    return mixin


def test_get_board_configuration_uses_agile_api_root(
    board_mixin: BoardSettingsMixin,
) -> None:
    """Board configuration must use /rest/agile/1.0, not Jira platform v3."""
    board_mixin.jira.get.return_value = {
        "id": 100,
        "columnConfig": {"columns": []},
    }

    result = board_mixin.get_board_configuration(100)

    assert result["id"] == 100
    board_mixin.jira.resource_url.assert_called_once_with(
        "board/100/configuration", api_root="rest/agile", api_version="1.0"
    )
    board_mixin.jira.get.assert_called_once_with(
        "https://test.atlassian.net/rest/agile/1.0/board/100/configuration",
        params=None,
    )


def test_list_boards_sends_official_query_parameters(
    board_mixin: BoardSettingsMixin,
) -> None:
    """Board discovery should preserve official Agile query names."""
    board_mixin.jira.get.return_value = {"values": [{"id": 100}]}

    result = board_mixin.list_board_settings(
        board_name="Delivery",
        project_key_or_id="PROJ",
        board_type="scrum",
        start_at=10,
        max_results=25,
    )

    assert result == {"values": [{"id": 100}]}
    board_mixin.jira.get.assert_called_once_with(
        "https://test.atlassian.net/rest/agile/1.0/board",
        params={
            "name": "Delivery",
            "projectKeyOrId": "PROJ",
            "type": "scrum",
            "startAt": 10,
            "maxResults": 25,
        },
    )


def test_toggle_board_feature_sends_exact_body(
    board_mixin: BoardSettingsMixin,
) -> None:
    """Feature toggles must use the documented body and endpoint."""
    board_mixin.jira.put.return_value = {"features": []}

    result = board_mixin.toggle_board_feature(100, "SIMPLE_ROADMAP", enabling=True)

    assert result == {"features": []}
    board_mixin.jira.put.assert_called_once_with(
        "https://test.atlassian.net/rest/agile/1.0/board/100/features",
        data={"boardId": 100, "feature": "SIMPLE_ROADMAP", "enabling": True},
    )


def test_board_property_write_uses_custom_property_endpoint(
    board_mixin: BoardSettingsMixin,
) -> None:
    """Board-property writes are explicit custom-property operations."""
    board_mixin.jira.put.return_value = {"value": {"owner": "mcp"}}

    result = board_mixin.set_board_property(100, "admin.snapshot", {"owner": "mcp"})

    assert result == {"value": {"owner": "mcp"}}
    board_mixin.jira.put.assert_called_once_with(
        "https://test.atlassian.net/rest/agile/1.0/board/100/properties/admin.snapshot",
        data={"owner": "mcp"},
    )


def test_board_property_delete_uses_official_delete_endpoint(
    board_mixin: BoardSettingsMixin,
) -> None:
    """Deleting a custom board property must remain separate from board deletion."""
    board_mixin.jira.delete.return_value = None

    assert board_mixin.delete_board_property(100, "admin.snapshot") is None
    board_mixin.jira.delete.assert_called_once_with(
        "https://test.atlassian.net/rest/agile/1.0/board/100/properties/admin.snapshot"
    )


@pytest.mark.parametrize("value", [None, "x" * 32769])
def test_board_property_write_rejects_null_or_oversized_values(
    board_mixin: BoardSettingsMixin, value: object
) -> None:
    """The typed board property endpoint must receive valid bounded JSON."""
    with pytest.raises(ValueError, match="(null|32768 bytes)"):
        board_mixin.set_board_property(100, "admin.snapshot", value)

    board_mixin.jira.put.assert_not_called()


def test_board_property_write_rejects_non_serializable_values(
    board_mixin: BoardSettingsMixin,
) -> None:
    """Property serialization failures must be reported as validation errors."""
    with pytest.raises(ValueError, match="JSON serializable"):
        board_mixin.set_board_property(100, "admin.snapshot", object())

    board_mixin.jira.put.assert_not_called()


def test_full_board_projects_reject_pagination_arguments(
    board_mixin: BoardSettingsMixin,
) -> None:
    """The full projects endpoint does not accept pagination parameters."""
    with pytest.raises(ValueError, match="does not support"):
        board_mixin.get_board_projects(100, full=True, start_at=1)

    board_mixin.jira.get.assert_not_called()


def test_board_settings_reject_data_center(board_mixin: BoardSettingsMixin) -> None:
    """The Cloud Agile endpoint must not silently become a DC fallback."""
    board_mixin.config.is_cloud = False

    with pytest.raises(ValueError, match="Jira Cloud"):
        board_mixin.get_board_configuration(100)


@pytest.mark.security_regression
@pytest.mark.parametrize("key", ["..", "."])
def test_board_property_writes_reject_dot_segment_keys(
    board_mixin: BoardSettingsMixin, key: str
) -> None:
    """A '..' key must not retarget the write at the board itself."""
    with pytest.raises(ValueError, match="not allowed"):
        board_mixin.delete_board_property(100, key)
    with pytest.raises(ValueError, match="not allowed"):
        board_mixin.set_board_property(100, key, {"a": 1})
    board_mixin.jira.put.assert_not_called()
    board_mixin.jira.delete.assert_not_called()


@pytest.mark.security_regression
def test_list_boards_hides_boards_outside_the_project_allowlist(
    board_mixin: BoardSettingsMixin,
) -> None:
    """Boards located outside JIRA_PROJECTS_FILTER are not listed."""
    board_mixin.config.projects_filter = "ALLOWED"
    board_mixin.jira.get.return_value = {
        "isLast": True,
        "values": [
            {"id": 1, "location": {"projectKey": "ALLOWED"}},
            {"id": 2, "location": {"projectKey": "OTHER"}},
        ],
    }

    result = board_mixin.list_board_settings()

    assert [board["id"] for board in result["values"]] == [1]
    assert result["isLast"] is True
