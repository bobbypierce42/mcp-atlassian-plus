"""Tests for Jira Cloud status inventory and usage mapping operations."""

from unittest.mock import MagicMock, call

import pytest

from mcp_atlassian.jira import JiraConfig
from mcp_atlassian.jira.status_administration import StatusAdministrationMixin


@pytest.fixture
def status_mixin() -> StatusAdministrationMixin:
    """Create a status mixin with a mocked Jira transport."""
    config = MagicMock(spec=JiraConfig)
    config.url = "https://test.atlassian.net"
    config.username = "test@example.com"
    config.api_token = "test-token"
    config.auth_type = "pat"
    config.is_cloud = True
    mixin = StatusAdministrationMixin(config=config)
    mixin.jira = MagicMock()
    mixin.jira.resource_url.side_effect = lambda resource, api_version: (
        f"https://test.atlassian.net/rest/api/{api_version}/{resource}"
    )
    return mixin


def test_list_statuses_follows_pages_and_preserves_status_ids(
    status_mixin: StatusAdministrationMixin,
) -> None:
    """Global status inventory must follow Jira pagination and retain IDs."""
    status_mixin.jira.get.side_effect = [
        {
            "startAt": 0,
            "maxResults": 2,
            "total": 3,
            "isLast": False,
            "nextPage": (
                "https://test.atlassian.net/rest/api/3/statuses/search"
                "?startAt=2&maxResults=2&includeGlobalStatuses=true"
            ),
            "values": [
                {
                    "id": 10000,
                    "name": "To Do",
                    "scope": {"type": "GLOBAL"},
                    "statusCategory": "TODO",
                }
            ],
        },
        {
            "startAt": 2,
            "maxResults": 2,
            "total": 3,
            "isLast": True,
            "values": [
                {
                    "id": "10001",
                    "name": "In Progress",
                    "scope": {"type": "GLOBAL"},
                    "statusCategory": "IN_PROGRESS",
                },
                {
                    "id": "10002",
                    "name": "Done",
                    "scope": {"type": "GLOBAL"},
                    "statusCategory": "DONE",
                },
            ],
        },
    ]

    result = status_mixin.list_statuses(include_global_statuses=True, max_results=2)

    assert [status["id"] for status in result["values"]] == [
        "10000",
        "10001",
        "10002",
    ]
    assert result["values"][0]["scope"] == {"type": "GLOBAL"}
    assert result["isLast"] is True
    assert "nextPage" not in result
    assert status_mixin.jira.get.call_args_list == [
        call(
            "https://test.atlassian.net/rest/api/3/statuses/search",
            params={
                "startAt": 0,
                "maxResults": 2,
                "includeGlobalStatuses": True,
            },
        ),
        call(
            "https://test.atlassian.net/rest/api/3/statuses/search",
            params={
                "startAt": "2",
                "maxResults": "2",
                "includeGlobalStatuses": "true",
            },
        ),
    ]


def test_get_status_quotes_id_or_name(
    status_mixin: StatusAdministrationMixin,
) -> None:
    """Status lookup must treat the ID or name as one URL path segment."""
    status_mixin.jira.get.return_value = {
        "id": "10000",
        "name": "In Progress / Review",
    }

    result = status_mixin.get_status("In Progress / Review")

    assert result["id"] == "10000"
    status_mixin.jira.get.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/status/In%20Progress%20%2F%20Review",
        params=None,
    )


def test_get_statuses_by_ids_preserves_exact_string_query_values(
    status_mixin: StatusAdministrationMixin,
) -> None:
    """Bulk lookup must send status IDs as repeated string query values."""
    status_mixin.jira.get.return_value = [
        {"id": "10000", "name": "In Progress"},
        {"id": 10001, "name": "Done"},
    ]

    result = status_mixin.get_statuses_by_ids(["10000", "10001"])

    assert [status["id"] for status in result] == ["10000", "10001"]
    status_mixin.jira.get.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/statuses",
        params={"id": ["10000", "10001"]},
    )


def test_status_workflow_usages_follow_cursor(
    status_mixin: StatusAdministrationMixin,
) -> None:
    """Workflow usage pages must be aggregated without losing workflow IDs."""
    status_mixin.jira.get.side_effect = [
        {
            "statusId": "10000",
            "workflows": {
                "nextPageToken": "cursor-1",
                "values": [{"id": "workflow-1"}],
            },
        },
        {
            "statusId": "10000",
            "workflows": {"values": [{"id": "workflow-2"}]},
        },
    ]

    result = status_mixin.get_status_workflow_usages("10000")

    assert result == {
        "statusId": "10000",
        "workflows": {
            "values": [{"id": "workflow-1"}, {"id": "workflow-2"}],
        },
    }
    assert status_mixin.jira.get.call_args_list == [
        call(
            "https://test.atlassian.net/rest/api/3/statuses/10000/workflowUsages",
            params={"maxResults": 50},
        ),
        call(
            "https://test.atlassian.net/rest/api/3/statuses/10000/workflowUsages",
            params={"maxResults": 50, "nextPageToken": "cursor-1"},
        ),
    ]


def test_map_statuses_returns_workflow_and_project_ids(
    status_mixin: StatusAdministrationMixin,
) -> None:
    """A status map must join each inventory row to official usage IDs."""
    status_mixin.jira.get.side_effect = [
        {
            "startAt": 0,
            "maxResults": 50,
            "total": 1,
            "isLast": True,
            "values": [
                {
                    "id": "10000",
                    "name": "In Progress",
                    "scope": {"type": "GLOBAL"},
                    "statusCategory": "IN_PROGRESS",
                }
            ],
        },
        {
            "statusId": "10000",
            "workflows": {"values": [{"id": "workflow-1"}]},
        },
        {
            "statusId": "10000",
            "projects": {"values": [{"id": "100"}, {"id": "200"}]},
        },
    ]

    result = status_mixin.map_statuses()

    assert result["status_ids"] == ["10000"]
    assert result["workflows_by_status"]["10000"] == ["workflow-1"]
    assert result["projects_by_status"]["10000"] == ["100", "200"]
    assert result["statuses"][0]["name"] == "In Progress"


def test_empty_explicit_status_id_selection_fails_closed(
    status_mixin: StatusAdministrationMixin,
) -> None:
    """An explicit empty selection must not silently expand to every status."""
    with pytest.raises(ValueError, match="status_ids must contain at least one ID"):
        status_mixin.map_statuses(status_ids=[])
    status_mixin.jira.get.assert_not_called()


def test_status_administration_rejects_data_center(
    status_mixin: StatusAdministrationMixin,
) -> None:
    """Cloud-only status administration must not infer a Data Center endpoint."""
    status_mixin.config.is_cloud = False

    with pytest.raises(ValueError, match="Cloud only"):
        status_mixin.list_statuses()
    status_mixin.jira.get.assert_not_called()
