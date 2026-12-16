"""Tests for Jira workflow administration models."""

from mcp_atlassian.models.jira import (
    JiraWorkflowCapabilities,
    JiraWorkflowDefinition,
    JiraWorkflowReadResponse,
    JiraWorkflowValidationResult,
)


def _workflow_payload() -> dict:
    """Return a representative lossless workflow graph payload."""
    return {
        "id": "workflow-1",
        "name": "Delivery workflow",
        "description": "A workflow used by the test project.",
        "version": {"id": "version-1", "versionNumber": 4},
        "statuses": [{"id": "10000", "name": "To Do", "statusCategory": "TODO"}],
        "transitions": [
            {
                "id": "10",
                "name": "Start",
                "toStatusReference": "10001",
                "conditions": [
                    {
                        "ruleKey": "system:assignee-is",
                        "parameters": {"field": "assignee"},
                        "vendorExtension": {"future": True},
                    }
                ],
                "validators": [{"type": "fieldRequired", "field": "summary"}],
                "actions": [{"type": "updateIssueField", "field": "priority"}],
                "triggers": [{"type": "webhook", "configuration": {"id": "x"}}],
                "properties": {"jira.issue.editable": True},
            }
        ],
        "customGraphField": {"preserve": "me"},
    }


def test_workflow_definition_preserves_graph_and_unknown_rule_fields() -> None:
    """Workflow models must round-trip fields they do not understand."""
    payload = _workflow_payload()

    result = JiraWorkflowDefinition.from_api_response(payload)

    assert result.to_simplified_dict() == payload


def test_workflow_capabilities_preserve_rule_metadata() -> None:
    """Capabilities must retain Atlassian rule metadata for fail-closed checks."""
    payload = {
        "scope": {"type": "GLOBAL"},
        "projectTypes": ["software"],
        "rules": {
            "conditions": [{"ruleKey": "system:assignee-is", "source": "Atlassian"}]
        },
    }

    result = JiraWorkflowCapabilities.from_api_response(payload)

    assert result.to_simplified_dict() == payload


def test_validation_result_preserves_errors_warnings_and_raw_fields() -> None:
    """Validation results must expose all response details to the caller."""
    payload = {
        "valid": False,
        "errors": [{"elementReference": "transition:10", "message": "Invalid"}],
        "warnings": [{"message": "Review this rule"}],
        "serverDiagnostic": {"requestId": "request-1"},
    }

    result = JiraWorkflowValidationResult.from_api_response(payload)

    assert result.to_simplified_dict() == payload


def test_workflow_read_response_includes_default_empty_collections() -> None:
    """Empty official workflow envelopes retain their declared collections."""
    result = JiraWorkflowReadResponse.from_api_response({})

    assert result.to_simplified_dict() == {"statuses": [], "workflows": []}
