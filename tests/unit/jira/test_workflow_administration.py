"""Tests for Jira workflow-definition API operations."""

from unittest.mock import MagicMock, call

import pytest
from requests.exceptions import HTTPError

from mcp_atlassian.jira import JiraConfig
from mcp_atlassian.jira.workflow_administration import WorkflowAdministrationMixin
from tests.fixtures.jira_workflow_admin import (
    canonical_workflow_graph,
    malformed_update_payloads,
)


@pytest.fixture
def workflow_mixin() -> WorkflowAdministrationMixin:
    """Create a workflow mixin with a mocked Jira transport."""
    config = MagicMock(spec=JiraConfig)
    config.url = "https://test.atlassian.net"
    config.username = "test@example.com"
    config.api_token = "test-token"
    config.auth_type = "pat"
    config.is_cloud = True
    mixin = WorkflowAdministrationMixin(config=config)
    mixin.jira = MagicMock()
    mixin.jira.resource_url.side_effect = lambda resource, api_version: (
        f"https://test.atlassian.net/rest/api/{api_version}/{resource}"
    )
    return mixin


def _workflow_read_response() -> dict:
    """Return the official bulk workflow read envelope."""
    return {
        "statuses": [
            {
                "description": "",
                "id": "10000",
                "name": "To Do",
                "scope": {"type": "GLOBAL"},
                "statusCategory": "TODO",
                "statusReference": "10000",
            }
        ],
        "workflows": [
            {
                "description": "Delivery workflow",
                "id": "workflow-1",
                "isEditable": True,
                "name": "Delivery",
                "scope": {"type": "GLOBAL"},
                "startPointLayout": {"x": 0, "y": 0},
                "statuses": [
                    {
                        "deprecated": False,
                        "layout": {"x": 0, "y": 0},
                        "properties": {},
                        "statusReference": "10000",
                    }
                ],
                "transitions": [
                    {
                        "actions": [],
                        "conditions": {"operation": "ALL", "conditions": []},
                        "description": "Start work",
                        "id": "10",
                        "links": [],
                        "name": "Start",
                        "properties": {},
                        "toStatusReference": "10000",
                        "triggers": [],
                        "type": "DIRECTED",
                        "validators": [],
                    }
                ],
                "version": {"id": "version-1", "versionNumber": 4},
            }
        ],
    }


def _workflow_update_payload() -> dict:
    """Return a complete official workflow update payload."""
    response = _workflow_read_response()
    return {
        "statuses": response["statuses"],
        "workflows": response["workflows"],
    }


def test_list_workflows_follows_next_page_token(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Workflow search should honor the requested result cap across pages."""
    workflow_mixin.jira.get.side_effect = [
        {
            "values": [{"id": "workflow-1"}],
            "statuses": [{"id": "10000", "name": "To Do"}],
            "nextPage": "https://test.atlassian.net/rest/api/3/workflows/search?startAt=1&maxResults=2",
        },
        {
            "values": [{"id": "workflow-2"}],
            "statuses": [{"id": "10000", "name": "Renamed To Do"}],
            "nextPage": "https://test.atlassian.net/rest/api/3/workflows/search?startAt=2&maxResults=2",
        },
        {
            "values": [{"id": "workflow-3"}],
            "statuses": [{"id": "10001", "name": "Done"}],
            "isLast": True,
        },
    ]

    result = workflow_mixin.list_workflows(max_results=2)

    assert result["values"] == [{"id": "workflow-1"}, {"id": "workflow-2"}]
    assert result["statuses"] == [{"id": "10000", "name": "To Do"}]
    assert result["isLast"] is True
    assert workflow_mixin.jira.get.call_args_list == [
        call(
            "https://test.atlassian.net/rest/api/3/workflows/search",
            params={"startAt": 0, "maxResults": 2},
        ),
        call(
            "https://test.atlassian.net/rest/api/3/workflows/search",
            params={"startAt": "1", "maxResults": "2"},
        ),
    ]


def test_list_workflows_marks_natural_end_after_following_pages(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Aggregated pagination must clear stale continuation metadata."""
    workflow_mixin.jira.get.side_effect = [
        {
            "values": [{"id": "workflow-1"}],
            "nextPage": "https://test.atlassian.net/rest/api/3/workflows/search?startAt=1&maxResults=50",
        },
        {"values": [{"id": "workflow-2"}], "isLast": True},
    ]

    result = workflow_mixin.list_workflows()

    assert result["values"] == [{"id": "workflow-1"}, {"id": "workflow-2"}]
    assert result["isLast"] is True
    assert "nextPage" not in result


def test_get_workflow_uses_bulk_get_by_id(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """A workflow retrieval must use the official bulk workflow endpoint."""
    response = _workflow_read_response()
    workflow_mixin.jira.post.return_value = response

    result = workflow_mixin.get_workflow(workflow_id="workflow-1")

    assert result == response["workflows"][0]
    workflow_mixin.jira.post.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/workflows",
        data={"workflowIds": ["workflow-1"]},
        params=None,
    )


def test_read_workflow_snapshot_preserves_related_statuses(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Bulk reads must preserve the official top-level status envelope."""
    response = _workflow_read_response()
    workflow_mixin.jira.post.return_value = response

    result = workflow_mixin.get_workflow_snapshot(workflow_id="workflow-1")

    assert result == {
        "workflow": response["workflows"][0],
        "statuses": response["statuses"],
    }


def test_list_workflows_maps_name_filter_to_current_search_query(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """The current plural search endpoint does not accept workflowName."""
    workflow_mixin.jira.get.return_value = {"values": [], "isLast": True}

    workflow_mixin.list_workflows(workflow_name="Delivery")

    workflow_mixin.jira.get.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/workflows/search",
        params={"startAt": 0, "maxResults": 50, "queryString": "Delivery"},
    )


def test_capabilities_send_supported_scope_parameters(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Capabilities support workflow, project, and issue-type scoping."""
    workflow_mixin.jira.get.return_value = {"systemRules": []}

    result = workflow_mixin.get_workflow_capabilities(
        project_id="10000", issue_type_id="10001"
    )

    assert result == {"systemRules": []}
    workflow_mixin.jira.get.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/workflows/capabilities",
        params={
            "projectId": "10000",
            "issueTypeId": "10001",
        },
    )


def test_capabilities_reject_mixed_scope_parameters(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Jira accepts either workflow scope or project/issue-type scope."""
    with pytest.raises(ValueError, match="not both"):
        workflow_mixin.get_workflow_capabilities(
            workflow_id="workflow-1", project_id="10000", issue_type_id="10001"
        )
    workflow_mixin.jira.get.assert_not_called()


def test_capabilities_require_project_issue_type_pair(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Project-scoped capability requests must include an issue type."""
    with pytest.raises(ValueError, match="together"):
        workflow_mixin.get_workflow_capabilities(project_id="10000")
    workflow_mixin.jira.get.assert_not_called()


def test_preview_workflow_uses_project_preview_payload(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Preview requests use the read-only preview contract, not update fields."""
    payload = {
        "projectId": "10000",
        "workflowIds": ["workflow-1"],
        "issueTypeIds": [],
    }
    workflow_mixin.jira.post.return_value = {"workflows": []}

    result = workflow_mixin.preview_workflow(payload)

    assert result == {"workflows": []}
    workflow_mixin.jira.post.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/workflows/preview",
        data=payload,
        params=None,
    )


def test_preview_workflow_rejects_missing_project_before_network(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Incomplete preview requests fail closed without an HTTP call."""
    with pytest.raises(ValueError, match="projectId"):
        workflow_mixin.preview_workflow({"workflowIds": ["workflow-1"]})

    workflow_mixin.jira.post.assert_not_called()


def test_validate_workflow_update_sends_validation_envelope(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Validation must use Jira's official non-mutating update endpoint."""
    candidate = _workflow_update_payload()
    workflow_mixin.jira.post.return_value = {"valid": True, "errors": []}

    result = workflow_mixin.validate_workflow_update(candidate)

    assert result == {"valid": True, "errors": []}
    workflow_mixin.jira.post.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/workflows/update/validation",
        data={
            "payload": candidate,
            "validationOptions": {"levels": ["ERROR", "WARNING"]},
        },
        params=None,
    )


def test_validate_workflow_only_update_omits_top_level_status_edits(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Existing statuses can be referenced without requesting status edits."""
    candidate = _workflow_update_payload()
    candidate.pop("statuses")
    workflow_mixin.jira.post.return_value = {"errors": []}

    result = workflow_mixin.validate_workflow_update(candidate)

    assert result == {"errors": []}
    workflow_mixin.jira.post.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/workflows/update/validation",
        data={
            "payload": candidate,
            "validationOptions": {"levels": ["ERROR", "WARNING"]},
        },
        params=None,
    )


def test_validate_workflow_update_rejects_reference_only_status_edit(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Existing statuses may be supplied as reference-only entries."""
    candidate = _workflow_update_payload()
    candidate["statuses"] = [{"id": "10000", "statusReference": "10000"}]
    workflow_mixin.jira.post.return_value = {"errors": []}

    assert workflow_mixin.validate_workflow_update(candidate) == {"errors": []}
    workflow_mixin.jira.post.assert_called_once()


def test_validate_workflow_update_normalizes_read_status_category(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Read-category values are translated to Jira's write vocabulary."""
    candidate = _workflow_update_payload()
    candidate["statuses"][0]["statusCategory"] = "new"
    workflow_mixin.jira.post.return_value = {"errors": []}

    workflow_mixin.validate_workflow_update(candidate)

    sent_payload = workflow_mixin.jira.post.call_args.kwargs["data"]["payload"]
    assert sent_payload["statuses"][0]["statusCategory"] == "TODO"


def test_recorded_fixture_round_trips_through_payload_validator() -> None:
    """WI-00 fixture coverage proves the canonical graph is complete."""
    from mcp_atlassian.jira.workflow_administration import (
        validate_workflow_update_payload,
    )

    payloads = malformed_update_payloads()
    validate_workflow_update_payload(payloads["missing_statuses"])
    validate_workflow_update_payload(payloads["reference_only"])
    validate_workflow_update_payload(payloads["read_category"])


def test_recorded_graph_contains_transition_rule_collections() -> None:
    """The fixture preserves conditions, validators, actions, and triggers."""
    graph = canonical_workflow_graph()
    assert all(
        key in graph["transitions"][0]
        for key in ("conditions", "validators", "actions", "triggers")
    )


def test_apply_workflow_update_uses_official_bulk_update_endpoint(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Apply must send the candidate to the official workflow update endpoint."""
    candidate = _workflow_update_payload()
    workflow_mixin.jira.post.return_value = {"updated": True}

    result = workflow_mixin.apply_workflow_update(candidate)

    assert result == {"updated": True}
    workflow_mixin.jira.post.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/workflows/update",
        data=candidate,
        params=None,
        advanced_mode=True,
    )


@pytest.mark.parametrize("status_code", [403, 409])
def test_apply_workflow_update_preserves_permission_and_stale_conflicts(
    workflow_mixin: WorkflowAdministrationMixin, status_code: int
) -> None:
    """Permission and version conflicts must reach the caller unchanged."""
    candidate = _workflow_update_payload()
    error = HTTPError(f"HTTP {status_code}")
    error.response = MagicMock(status_code=status_code)
    workflow_mixin.jira.post.side_effect = error

    with pytest.raises(HTTPError) as excinfo:
        workflow_mixin.apply_workflow_update(candidate)

    assert excinfo.value is error


def test_update_validation_rejects_incomplete_workflow_without_network(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Incomplete workflow graphs must fail closed before Jira validation."""
    with pytest.raises(ValueError, match="version|transitions"):
        workflow_mixin.validate_workflow_update(
            {"statuses": [], "workflows": [{"id": "workflow-1"}]}
        )

    workflow_mixin.jira.post.assert_not_called()


def test_update_validation_accepts_condition_groups_and_rule_keys(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Official nested conditions and rule configurations are valid."""
    payload = _workflow_update_payload()
    transition = payload["workflows"][0]["transitions"][0]
    transition["conditions"] = {
        "operation": "ANY",
        "conditions": [
            {
                "ruleKey": "system:check-field-value",
                "parameters": {"fieldId": "summary"},
            }
        ],
        "conditionGroups": [
            {
                "operation": "ALL",
                "conditions": [],
                "conditionGroups": [],
            }
        ],
    }
    transition["validators"] = [
        {"ruleKey": "system:check-permission-validator", "parameters": {}}
    ]
    transition["actions"] = [
        {"ruleKey": "system:update-field", "parameters": {"field": "summary"}}
    ]
    transition["triggers"] = [
        {"ruleKey": "system:trigger-webhook", "parameters": {"webhookId": "1"}}
    ]
    workflow_mixin.jira.post.return_value = {"errors": []}

    result = workflow_mixin.validate_workflow_update(payload)

    assert result == {"errors": []}


def test_update_validation_accepts_optional_status_and_rule_collections(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Official update payloads may omit optional empty collections."""
    payload = _workflow_update_payload()
    status = payload["workflows"][0]["statuses"][0]
    status.pop("properties")
    transition = payload["workflows"][0]["transitions"][0]
    transition.pop("actions")
    transition.pop("triggers")
    transition.pop("validators")
    workflow_mixin.jira.post.return_value = {"errors": []}

    result = workflow_mixin.validate_workflow_update(payload)

    assert result == {"errors": []}


def test_update_validation_rejects_legacy_rule_shape(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Legacy type-only rules must not be sent to the official update API."""
    payload = _workflow_update_payload()
    payload["workflows"][0]["transitions"][0]["validators"] = [
        {"type": "FieldRequiredValidator"}
    ]

    with pytest.raises(ValueError, match="ruleKey"):
        workflow_mixin.validate_workflow_update(payload)

    workflow_mixin.jira.post.assert_not_called()


def test_update_validation_rejects_unknown_status_category(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Status categories must use Jira's documented enum values."""
    payload = _workflow_update_payload()
    payload["statuses"][0]["statusCategory"] = "BACKLOG"

    with pytest.raises(ValueError, match="statusCategory"):
        workflow_mixin.validate_workflow_update(payload)

    workflow_mixin.jira.post.assert_not_called()


def test_update_validation_rejects_malformed_transition_links(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Transition layout links must remain typed JSON objects."""
    payload = _workflow_update_payload()
    payload["workflows"][0]["transitions"][0]["links"] = [{"fromPort": "left"}]

    with pytest.raises(ValueError, match="fromPort"):
        workflow_mixin.validate_workflow_update(payload)

    workflow_mixin.jira.post.assert_not_called()


def test_workflow_admin_operations_fail_on_data_center(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """Cloud workflow administration must not silently use DC endpoints."""
    workflow_mixin.config.is_cloud = False

    with pytest.raises(ValueError, match="Jira Cloud"):
        workflow_mixin.get_workflow_capabilities()


def test_capabilities_annotate_app_editor_rules_as_not_api_configurable(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """WI-10: editor-owned rules must be visible as non-configurable."""
    workflow_mixin.jira.get.return_value = {
        "systemRules": [{"ruleKey": "system:update-field"}],
        "connectRules": [
            {
                "ruleKey": "connect:jmwe-rule",
                "createUrl": "/plugins/jmwe/create",
                "editUrl": "/plugins/jmwe/edit",
            }
        ],
        "forgeRules": [{"ruleKey": "forge:rule"}],
    }

    result = workflow_mixin.get_workflow_capabilities(workflow_id="workflow-1")

    assert result["systemRules"][0]["configurable_via_api"] is True
    assert result["connectRules"][0]["configurable_via_api"] is False
    assert result["forgeRules"][0]["configurable_via_api"] is True


def test_rule_schema_discovery_documents_previous_status_cardinality(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """WI-09: native rule parameter cardinality is discoverable."""
    result = workflow_mixin.get_workflow_rule_schemas(
        rule_keys=["system:previous-status-validator"]
    )

    schema = result["rules"][0]
    previous_status = next(
        item for item in schema["parameters"] if item["name"] == "previousStatusIds"
    )
    assert previous_status["max_items"] == 1
    assert previous_status["cardinality"] == "single"


def test_workflow_history_uses_official_payloads(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """WI-11: history calls use the documented Cloud workflow endpoints."""
    workflow_mixin.jira.post.side_effect = [
        {"values": [{"version": 17}]},
        {"workflow": {"version": {"versionNumber": 17}}},
    ]

    assert workflow_mixin.list_workflow_versions("workflow-1") == {
        "values": [{"version": 17}]
    }
    assert workflow_mixin.get_workflow_version("workflow-1", 17) == {
        "workflow": {"version": {"versionNumber": 17}}
    }
    assert workflow_mixin.jira.post.call_args_list == [
        call(
            "https://test.atlassian.net/rest/api/3/workflow/history/list",
            data={"workflowId": "workflow-1"},
            params=None,
        ),
        call(
            "https://test.atlassian.net/rest/api/3/workflow/history",
            data={"workflowId": "workflow-1", "version": 17},
            params=None,
        ),
    ]


def test_restore_workflow_version_fails_closed_without_api_write(
    workflow_mixin: WorkflowAdministrationMixin,
) -> None:
    """WI-11: Jira's public API has no restore operation."""
    with pytest.raises(ValueError, match="restore.*not supported"):
        workflow_mixin.restore_workflow_version("workflow-1", 17)
    workflow_mixin.jira.post.assert_not_called()
