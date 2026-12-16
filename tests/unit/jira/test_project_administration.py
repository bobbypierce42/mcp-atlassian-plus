"""Tests for official Jira Cloud project-administration operations."""

from unittest.mock import MagicMock

import pytest

from mcp_atlassian.jira import JiraConfig
from mcp_atlassian.jira.project_administration import ProjectAdministrationMixin


@pytest.fixture
def project_mixin() -> ProjectAdministrationMixin:
    """Create a project-administration mixin with a mocked Jira transport."""
    config = MagicMock(spec=JiraConfig)
    config.url = "https://test.atlassian.net"
    config.auth_type = "pat"
    config.is_cloud = True
    mixin = ProjectAdministrationMixin(config=config)
    mixin.jira = MagicMock()
    mixin.jira.resource_url.side_effect = lambda resource, api_version: (
        f"https://test.atlassian.net/rest/api/{api_version}/{resource}"
    )
    return mixin


def test_get_project_administration_uses_platform_v3(
    project_mixin: ProjectAdministrationMixin,
) -> None:
    """Project administration reads must use the documented Cloud v3 endpoint."""
    project_mixin.jira.get.return_value = {"id": "10000", "key": "PROJ"}

    result = project_mixin.get_project_administration("PROJ", expand="description,lead")

    assert result == {"id": "10000", "key": "PROJ"}
    project_mixin.jira.get.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/project/PROJ",
        params={"expand": "description,lead"},
    )


def test_get_project_features_uses_feature_endpoint(
    project_mixin: ProjectAdministrationMixin,
) -> None:
    """Project feature inspection must be independent from workflow schemes."""
    project_mixin.jira.get.return_value = {"features": []}

    assert project_mixin.get_project_features("10000") == {"features": []}
    project_mixin.jira.get.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/project/10000/features",
        params=None,
    )


def test_set_project_feature_state_sends_exact_body(
    project_mixin: ProjectAdministrationMixin,
) -> None:
    """Feature-state writes must be explicit and constrained to valid states."""
    project_mixin.jira.put.return_value = {"features": []}

    result = project_mixin.set_project_feature_state(
        "10000", "jsw.classic.backlog", "ENABLED"
    )

    assert result == {"features": []}
    project_mixin.jira.put.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/project/10000/features/jsw.classic.backlog",
        data={"state": "ENABLED"},
    )

    with pytest.raises(ValueError, match="ENABLED or DISABLED"):
        project_mixin.set_project_feature_state("10000", "feature", "ON")


def test_project_property_write_is_not_a_generic_rest_escape_hatch(
    project_mixin: ProjectAdministrationMixin,
) -> None:
    """Only the typed project-property endpoint is exposed for custom metadata."""
    project_mixin.jira.put.return_value = {"value": {"owner": "mcp"}}

    result = project_mixin.set_project_property(
        "PROJ", "admin.snapshot", {"owner": "mcp"}
    )

    assert result == {"value": {"owner": "mcp"}}
    project_mixin.jira.put.assert_called_once_with(
        "https://test.atlassian.net/rest/api/3/project/PROJ/properties/admin.snapshot",
        data={"owner": "mcp"},
    )


@pytest.mark.security_regression
@pytest.mark.parametrize("key", ["..", "."])
def test_property_writes_reject_dot_segment_keys(
    project_mixin: ProjectAdministrationMixin, key: str
) -> None:
    """A '..' key must not retarget the write at the project itself."""
    with pytest.raises(ValueError, match="not allowed"):
        project_mixin.delete_project_property("PROJ", key)
    with pytest.raises(ValueError, match="not allowed"):
        project_mixin.set_project_property("PROJ", key, {"a": 1})
    with pytest.raises(ValueError, match="not allowed"):
        project_mixin.get_project_property("PROJ", key)
    project_mixin.jira.get.assert_not_called()
    project_mixin.jira.put.assert_not_called()
    project_mixin.jira.delete.assert_not_called()
