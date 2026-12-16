"""Tests for lossless Jira board-settings models."""

from mcp_atlassian.models.jira import (
    JiraBoardConfiguration,
    JiraBoardFeatures,
    JiraBoardSettings,
)


def test_board_settings_models_preserve_unknown_fields() -> None:
    """Board configuration details added by Jira must not be discarded."""
    board = JiraBoardSettings.from_api_response(
        {"id": 100, "name": "Delivery", "type": "scrum", "future": {"x": 1}}
    )
    configuration = JiraBoardConfiguration.from_api_response(
        {"id": 100, "columnConfig": {"columns": []}, "newSetting": True}
    )
    features = JiraBoardFeatures.from_api_response(
        {"features": [{"boardFeature": "SIMPLE_ROADMAP"}], "future": "keep"}
    )

    assert board.to_simplified_dict()["future"] == {"x": 1}
    assert configuration.to_simplified_dict()["newSetting"] is True
    assert features.to_simplified_dict()["future"] == "keep"
