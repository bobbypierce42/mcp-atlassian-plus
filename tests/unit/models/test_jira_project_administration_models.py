"""Tests for lossless Jira project-administration models."""

from mcp_atlassian.models.jira import JiraProjectAdministration, JiraProjectFeatures


def test_project_models_preserve_unknown_fields() -> None:
    """Project setup metadata must survive model round-trip."""
    project = JiraProjectAdministration.from_api_response(
        {"id": "10000", "key": "PROJ", "name": "Delivery", "future": True}
    )
    features = JiraProjectFeatures.from_api_response(
        {"features": [{"feature": "jsw.classic.backlog"}], "future": {"x": 1}}
    )

    assert project.to_simplified_dict()["future"] is True
    assert features.to_simplified_dict()["future"] == {"x": 1}
