"""Opt-in Jira Cloud workflow-administration integration coverage."""

from __future__ import annotations

import copy
import os
from typing import Any

import pytest

from mcp_atlassian.jira import JiraFetcher
from mcp_atlassian.jira.config import JiraConfig


def _require_admin_environment() -> None:
    """Skip unless the caller explicitly selected a disposable admin fixture."""
    required = (
        "JIRA_URL",
        "JIRA_USERNAME",
        "JIRA_API_TOKEN",
        "JIRA_ADMIN_TEST_PROJECT_ID",
        "JIRA_ADMIN_TEST_WORKFLOW_ID",
    )
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        pytest.skip("Missing Jira administration integration environment")
    if os.getenv("JIRA_ADMIN_LIVE_TESTS", "false").lower() != "true":
        pytest.skip("Set JIRA_ADMIN_LIVE_TESTS=true to run Jira admin integration")


@pytest.mark.integration
class TestJiraWorkflowAdministrationLive:
    """Read and optionally round-trip a disposable Cloud workflow."""

    @pytest.fixture(autouse=True)
    def require_explicit_flags(self, request: pytest.FixtureRequest) -> None:
        """Require both pytest flags and an environment gate."""
        if not request.config.getoption("--use-real-data", default=False):
            pytest.skip("Jira admin tests require --use-real-data")
        if not request.config.getoption("--use-real-admin-data", default=False):
            pytest.skip("Jira admin tests require --use-real-admin-data")
        _require_admin_environment()

    @pytest.fixture
    def jira_client(self) -> JiraFetcher:
        """Create a Cloud client without logging credentials."""
        client = JiraFetcher(config=JiraConfig.from_env())
        if not client.config.is_cloud:
            pytest.skip("Jira administration integration tests require Cloud")
        return client

    @pytest.fixture
    def target_ids(self) -> tuple[str, str]:
        """Return the pre-provisioned disposable project and workflow IDs."""
        return (
            os.environ["JIRA_ADMIN_TEST_PROJECT_ID"],
            os.environ["JIRA_ADMIN_TEST_WORKFLOW_ID"],
        )

    def test_export_capabilities_and_scheme_mapping(
        self, jira_client: JiraFetcher, target_ids: tuple[str, str]
    ) -> None:
        """The live fixture must support complete read-only inspection."""
        project_id, workflow_id = target_ids
        workflow = jira_client.get_workflow(workflow_id=workflow_id)
        assert workflow.get("version")
        capabilities = jira_client.get_workflow_capabilities(workflow_id=workflow_id)
        assert isinstance(capabilities, dict)
        schemes = jira_client.read_workflow_schemes(project_ids=[project_id])
        assert isinstance(schemes, list)

    def test_validate_and_optionally_round_trip_description(
        self, jira_client: JiraFetcher, target_ids: tuple[str, str]
    ) -> None:
        """Validate first; only an explicit second gate permits a live write."""
        _, workflow_id = target_ids
        original = jira_client.get_workflow(workflow_id=workflow_id)
        candidate = copy.deepcopy(original)
        original_description = original.get("description") or ""
        candidate["description"] = f"{original_description} [MCP admin test]"
        payload: dict[str, Any] = {"statuses": [], "workflows": [candidate]}

        validation = jira_client.validate_workflow_update(payload)
        errors = validation.get("errors")
        assert not errors, validation

        if os.getenv("JIRA_ADMIN_APPLY_LIVE_TESTS", "false").lower() != "true":
            return

        jira_client.apply_workflow_update(payload)
        try:
            reread = jira_client.get_workflow(workflow_id=workflow_id)
            assert reread.get("description") == candidate["description"]
        finally:
            reread = jira_client.get_workflow(workflow_id=workflow_id)
            restore = copy.deepcopy(original)
            restore["version"] = reread["version"]
            restore_payload: dict[str, Any] = {"statuses": [], "workflows": [restore]}
            restore_validation = jira_client.validate_workflow_update(restore_payload)
            assert not restore_validation.get("errors"), restore_validation
            jira_client.apply_workflow_update(restore_payload)
        restored = jira_client.get_workflow(workflow_id=workflow_id)
        assert restored.get("description") == original.get("description")
