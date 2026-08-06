"""Tests for Jira status-administration models."""

from mcp_atlassian.models.jira import JiraStatusDefinition, JiraStatusSearchPage


def test_status_definition_preserves_id_scope_category_and_unknown_fields() -> None:
    """Status IDs and scope metadata must survive an inventory round trip."""
    payload = {
        "id": 10000,
        "name": "In Progress",
        "description": "Work is underway.",
        "scope": {"type": "GLOBAL"},
        "statusCategory": "IN_PROGRESS",
        "futureStatusField": {"preserve": True},
    }

    result = JiraStatusDefinition.from_api_response(payload)

    assert result.to_simplified_dict() == {
        **payload,
        "id": "10000",
    }


def test_status_search_page_preserves_pagination_metadata() -> None:
    """The search envelope must remain usable for deterministic pagination."""
    payload = {
        "startAt": 0,
        "maxResults": 50,
        "total": 1,
        "isLast": True,
        "values": [{"id": "10000", "name": "In Progress"}],
    }

    result = JiraStatusSearchPage.from_api_response(payload)

    assert result.to_simplified_dict() == payload
