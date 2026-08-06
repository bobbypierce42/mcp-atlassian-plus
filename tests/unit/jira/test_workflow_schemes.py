"""Tests for Jira workflow-scheme API operations."""

from unittest.mock import MagicMock, call, patch

import pytest

from mcp_atlassian.jira import JiraConfig
from mcp_atlassian.jira.workflow_schemes import WorkflowSchemeAdministrationMixin


@pytest.fixture
def scheme_mixin() -> WorkflowSchemeAdministrationMixin:
    """Create a workflow-scheme mixin with a mocked Jira transport."""
    config = MagicMock(spec=JiraConfig)
    config.url = "https://test.atlassian.net"
    config.username = "test@example.com"
    config.api_token = "test-token"
    config.auth_type = "pat"
    config.is_cloud = True
    mixin = WorkflowSchemeAdministrationMixin(config=config)
    mixin.jira = MagicMock()
    mixin.jira.resource_url.side_effect = lambda resource, api_version: (
        f"https://test.atlassian.net/rest/api/{api_version}/{resource}"
    )
    return mixin


def _scheme_read_response() -> dict:
    """Return the official nested workflow-scheme read representation."""
    return {
        "id": "scheme-1",
        "name": "Delivery scheme",
        "description": "Maps delivery issue types.",
        "defaultWorkflow": {
            "id": "workflow-1",
            "name": "Delivery",
            "version": {"id": "workflow-version-1", "versionNumber": 4},
        },
        "scope": {"type": "GLOBAL"},
        "version": {"id": "scheme-version-1", "versionNumber": 2},
        "workflowsForIssueTypes": [
            {
                "issueTypeIds": ["10000"],
                "workflow": {
                    "id": "workflow-2",
                    "name": "Bug workflow",
                    "version": {"id": "workflow-version-2", "versionNumber": 1},
                },
            }
        ],
    }


def test_read_workflow_schemes_sends_project_and_scheme_ids(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """Bulk scheme reads must use the official workflow-scheme read endpoint."""
    scheme_mixin.jira.post.return_value = [{"id": "scheme-1"}]

    result = scheme_mixin.read_workflow_schemes(
        project_ids=["10000"], workflow_scheme_ids=["scheme-1"]
    )

    assert result == [{"id": "scheme-1"}]
    scheme_mixin.jira.post.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/workflowscheme/read",
        data={"projectIds": ["10000"], "workflowSchemeIds": ["scheme-1"]},
        params=None,
    )


def test_read_workflow_schemes_accepts_official_response_list(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """The bulk read endpoint returns a list of nested scheme objects."""
    response = [_scheme_read_response()]
    scheme_mixin.jira.post.return_value = response

    result = scheme_mixin.read_workflow_schemes(workflow_scheme_ids=["scheme-1"])

    assert result == response


def test_workflow_scheme_read_is_projected_to_update_shape(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """Read and update representations must be compared semantically."""
    scheme = _scheme_read_response()

    result = scheme_mixin.workflow_scheme_update_projection(scheme)

    assert result == {
        "id": "scheme-1",
        "name": "Delivery scheme",
        "description": "Maps delivery issue types.",
        "defaultWorkflowId": "workflow-1",
        "version": {"id": "scheme-version-1", "versionNumber": 2},
        "workflowsForIssueTypes": [
            {"issueTypeIds": ["10000"], "workflowId": "workflow-2"}
        ],
    }


def test_get_project_associations_uses_project_query_parameter(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """Project associations must remain separate from scheme updates."""
    scheme_mixin.jira.get.return_value = {"values": [{"projectId": "10000"}]}

    result = scheme_mixin.get_workflow_scheme_project_associations(["10000"])

    assert result == {"values": [{"projectId": "10000"}]}
    scheme_mixin.jira.get.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/workflowscheme/project?projectId=10000",
        params=None,
    )


def test_get_project_associations_repeats_project_query_parameter(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """Multiple project IDs must use the documented repeated query parameter."""
    scheme_mixin.jira.get.return_value = {"values": []}

    scheme_mixin.get_workflow_scheme_project_associations(["10000", "10001"])

    scheme_mixin.jira.get.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/workflowscheme/project?projectId=10000&projectId=10001",
        params=None,
    )


def test_assign_workflow_scheme_to_project_uses_official_put(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """Project assignment must use the documented PUT endpoint and body."""
    scheme_mixin.jira.put.return_value = None

    result = scheme_mixin.assign_workflow_scheme_to_project("10000", "scheme-1")

    assert result is None
    scheme_mixin.jira.put.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/workflowscheme/project",
        data={"projectId": "10000", "workflowSchemeId": "scheme-1"},
    )


def test_update_workflow_scheme_uses_immediate_scheme_endpoint(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """New-style scheme updates must send the version and status mappings."""
    candidate = {
        "id": "scheme-1",
        "name": "Delivery scheme",
        "description": "Maps delivery issue types.",
        "version": {"id": "scheme-version-1", "versionNumber": 2},
        "workflowsForIssueTypes": [],
    }
    scheme_mixin.jira.post.return_value = {"id": "task-1"}

    result = scheme_mixin.update_workflow_scheme(candidate)

    assert result == {"id": "task-1"}
    scheme_mixin.jira.post.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/workflowscheme/update",
        data=candidate,
        params=None,
        advanced_mode=True,
    )


def test_update_workflow_scheme_rejects_non_object_response(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """Scheme updates must fail with a clear error on malformed responses."""
    scheme_mixin._post_api3_with_metadata = MagicMock(return_value=[])

    with pytest.raises(ValueError, match="response must be an object"):
        scheme_mixin.update_workflow_scheme(
            {
                "id": "scheme-1",
                "name": "Delivery scheme",
                "description": "Maps delivery issue types.",
                "version": {"id": "scheme-version-1", "versionNumber": 2},
                "workflowsForIssueTypes": [],
            }
        )


def test_create_and_publish_draft_use_separate_operations(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """Draft creation and publishing must never be silently combined."""
    scheme_mixin.jira.post.side_effect = [{"draft": True}, {"published": True}]

    assert scheme_mixin.create_workflow_scheme_draft("scheme-1") == {"draft": True}
    assert scheme_mixin.publish_workflow_scheme_draft(
        "scheme-1", {"statusMappings": []}
    ) == {"published": True}
    assert scheme_mixin.jira.post.call_args_list == [
        call(
            "https://test.atlassian.net/rest/api/3/workflowscheme/scheme-1/createdraft",
            data={},
            params=None,
        ),
        call(
            "https://test.atlassian.net/rest/api/3/workflowscheme/scheme-1/draft/publish",
            data={"statusMappings": []},
            params=None,
            advanced_mode=True,
        ),
    ]


def test_scheme_and_task_path_segments_are_encoded(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """Caller-supplied identifiers must remain one URL path segment."""
    scheme_mixin.jira.post.return_value = {"draft": True}
    scheme_mixin.jira.get.return_value = {"status": "COMPLETE"}

    scheme_mixin.create_workflow_scheme_draft("scheme/one")
    scheme_mixin.get_task("task/one")

    assert scheme_mixin.jira.post.call_args.args[0].endswith(
        "/workflowscheme/scheme%2Fone/createdraft"
    )
    assert scheme_mixin.jira.get.call_args.args[0].endswith("/task/task%2Fone")


def test_publish_draft_validation_only_uses_official_query_parameter(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """Draft publication validation must not perform a publication write."""
    response = MagicMock()
    response.status_code = 204
    response.content = b""
    response.headers = {}
    response.history = []
    scheme_mixin.jira.post.return_value = response

    result = scheme_mixin.publish_workflow_scheme_draft(
        "scheme-1", {"statusMappings": []}, validate_only=True
    )

    assert result == {"status_code": 204, "validateOnly": True}
    scheme_mixin.jira.post.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/workflowscheme/scheme-1/draft/publish",
        data={"statusMappings": []},
        params={"validateOnly": True},
        advanced_mode=True,
    )


def test_publish_draft_rejects_non_object_response(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """Draft publication must fail with a clear error on malformed responses."""
    scheme_mixin._post_api3_with_metadata = MagicMock(return_value=[])

    with pytest.raises(ValueError, match="response must be an object"):
        scheme_mixin.publish_workflow_scheme_draft("scheme-1", {"statusMappings": []})


def test_bodyless_scheme_update_is_a_successful_structured_response(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """A documented bodyless 200 must not be treated as a failed write."""
    scheme_mixin.jira.post.return_value = None

    result = scheme_mixin.update_workflow_scheme(
        {
            "id": "scheme-1",
            "name": "Delivery scheme",
            "description": "Maps delivery issue types.",
            "version": {"id": "scheme-version-1", "versionNumber": 2},
            "workflowsForIssueTypes": [],
        }
    )

    assert result == {"status_code": 200}


def test_async_scheme_response_retains_location_from_redirect(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """A followed 303 must retain its task Location for bounded polling."""
    response = MagicMock()
    response.status_code = 200
    response.content = b'{"taskId":"task-1"}'
    response.headers = {}
    redirect = MagicMock()
    redirect.headers = {"Location": "https://test.atlassian.net/rest/api/3/task/task-1"}
    response.history = [redirect]
    response.json.return_value = {"taskId": "task-1"}
    scheme_mixin.jira.post.return_value = response

    result = scheme_mixin.update_workflow_scheme(
        {
            "id": "scheme-1",
            "name": "Delivery scheme",
            "description": "Maps delivery issue types.",
            "version": {"id": "scheme-version-1", "versionNumber": 2},
            "workflowsForIssueTypes": [],
        }
    )

    assert result == {
        "taskId": "task-1",
        "location": "https://test.atlassian.net/rest/api/3/task/task-1",
        "status_code": 200,
    }


def test_update_workflow_scheme_rejects_missing_description(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """The official immediate scheme update requires description."""
    with pytest.raises(ValueError, match="description"):
        scheme_mixin.update_workflow_scheme(
            {
                "id": "scheme-1",
                "name": "Delivery scheme",
                "version": {"id": "scheme-version-1", "versionNumber": 2},
                "workflowsForIssueTypes": [],
            }
        )

    scheme_mixin.jira.post.assert_not_called()


def test_required_workflow_scheme_mappings_uses_official_payload(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """Status migration preflight must use the documented mappings endpoint."""
    payload = {
        "id": "scheme-1",
        "defaultWorkflowId": "workflow-1",
        "workflowsForIssueTypes": [
            {"issueTypeIds": ["10000"], "workflowId": "workflow-2"}
        ],
    }
    scheme_mixin.jira.post.return_value = {"statusMappingsByIssueTypes": []}

    result = scheme_mixin.get_required_workflow_scheme_mappings(payload)

    assert result == {"statusMappingsByIssueTypes": []}
    scheme_mixin.jira.post.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/workflowscheme/update/mappings",
        data=payload,
        params=None,
    )


def test_required_workflow_scheme_mappings_rejects_invalid_default_workflow(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """Required-mapping preflight must reject malformed default workflow IDs."""
    with pytest.raises(ValueError, match="defaultWorkflowId"):
        scheme_mixin.get_required_workflow_scheme_mappings(
            {
                "id": "scheme-1",
                "defaultWorkflowId": 1,
                "workflowsForIssueTypes": [],
            }
        )

    scheme_mixin.jira.post.assert_not_called()


def test_draft_update_rejects_read_response_fields_before_network(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """Draft reads must be projected to the official update body explicitly."""
    with pytest.raises(ValueError, match="unsupported keys"):
        scheme_mixin.update_workflow_scheme_draft(
            "scheme-1", {"id": "scheme-1", "description": "updated"}
        )

    scheme_mixin.jira.put.assert_not_called()


def test_wait_for_task_polls_until_complete(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """Asynchronous Cloud writes must be bounded and observable."""
    scheme_mixin.jira.get.side_effect = [
        {"status": "ENQUEUED"},
        {"status": "COMPLETE", "result": "ok"},
    ]

    with patch("mcp_atlassian.jira.workflow_schemes.time.sleep") as sleep:
        result = scheme_mixin.wait_for_task(
            "task-1", max_polls=2, poll_interval_seconds=0.25
        )

    assert result == {"status": "COMPLETE", "result": "ok"}
    assert scheme_mixin.jira.get.call_count == 2
    sleep.assert_called_once_with(0.25)


def test_wait_for_task_fails_on_failed_task(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
) -> None:
    """A failed asynchronous task must not be reported as a successful write."""
    scheme_mixin.jira.get.return_value = {"status": "FAILED", "error": "invalid"}

    with pytest.raises(ValueError, match="failed"):
        scheme_mixin.wait_for_task("task-1", max_polls=1)


@pytest.mark.parametrize("terminal_status", ["CANCEL_REQUESTED", "DEAD"])
def test_wait_for_task_fails_on_terminal_non_success_status(
    scheme_mixin: WorkflowSchemeAdministrationMixin,
    terminal_status: str,
) -> None:
    """Cancellation and dead-task states must not time out as apparent success."""
    scheme_mixin.jira.get.return_value = {"status": terminal_status}

    with pytest.raises(ValueError, match="failed"):
        scheme_mixin.wait_for_task("task-1", max_polls=1)
