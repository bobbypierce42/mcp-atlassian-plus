"""Tests for Jira workflow scheme administration models."""

from mcp_atlassian.models.jira import JiraWorkflowScheme


def test_workflow_scheme_preserves_mapping_and_version_fields() -> None:
    """A scheme model must round-trip issue-type mappings and versions."""
    payload = {
        "id": "scheme-1",
        "name": "Delivery scheme",
        "description": "Maps delivery issue types to workflows.",
        "defaultWorkflow": {
            "id": "workflow-1",
            "name": "Delivery workflow",
            "version": {"id": "version-1", "versionNumber": 4},
        },
        "workflowsForIssueTypes": [
            {"issueTypeIds": ["10000"], "workflowId": "workflow-1"}
        ],
        "statusMappingsByWorkflows": [
            {
                "oldWorkflowId": "workflow-old",
                "newWorkflowId": "workflow-1",
                "statusMappings": [{"oldStatusId": "1", "newStatusId": "10000"}],
            }
        ],
        "version": {"id": "scheme-version-1", "versionNumber": 2},
        "futureSchemeField": {"preserve": True},
    }

    result = JiraWorkflowScheme.from_api_response(payload)

    assert result.to_simplified_dict() == payload
