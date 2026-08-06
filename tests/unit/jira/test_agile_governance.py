"""Tests for read-only Agile governance checks."""

from mcp_atlassian.jira.agile_governance import evaluate_board_governance


def test_governance_detects_invalid_wip_bounds_and_duplicate_statuses() -> None:
    """Governance checks should flag configuration defects without writing Jira."""
    configuration = {
        "id": 100,
        "columnConfig": {
            "constraintType": "issueCount",
            "columns": [
                {
                    "name": "In Progress",
                    "min": 5,
                    "max": 2,
                    "statuses": [{"id": "2"}, {"id": "2"}],
                },
                {"name": "Done", "statuses": [{"id": "3"}]},
            ],
        },
    }

    result = evaluate_board_governance(configuration)

    assert result["overall"] == "fail"
    codes = {finding["code"] for finding in result["findings"]}
    assert "invalid_wip_bounds" in codes
    assert "duplicate_status_mapping" in codes


def test_governance_compares_board_statuses_with_workflow_graph() -> None:
    """A workflow graph should expose unmapped and invalid transition targets."""
    configuration = {
        "columnConfig": {
            "columns": [
                {"name": "To Do", "statuses": [{"id": "1"}]},
                {"name": "Done", "statuses": [{"id": "3"}]},
            ]
        }
    }
    workflow = {
        "statuses": [{"statusReference": "1"}, {"statusReference": "2"}],
        "transitions": [{"id": "10", "toStatusReference": "99"}],
    }

    result = evaluate_board_governance(configuration, workflow)

    codes = {finding["code"] for finding in result["findings"]}
    assert "workflow_status_not_mapped" in codes
    assert "transition_target_missing" in codes
    assert result["unsupported"]


def test_governance_falls_back_to_status_id_when_reference_is_null() -> None:
    """A null status reference must not discard a valid status ID."""
    configuration = {
        "columnConfig": {"columns": [{"name": "To Do", "statuses": [{"id": "1"}]}]}
    }
    workflow = {
        "statuses": [{"id": "1", "statusReference": None}],
        "transitions": [],
    }

    result = evaluate_board_governance(configuration, workflow)

    assert not any(
        finding["code"] == "workflow_status_not_mapped"
        for finding in result["findings"]
    )


def test_governance_treats_malformed_workflow_collections_as_empty() -> None:
    """Malformed optional workflow collections must not crash governance checks."""
    configuration = {"columnConfig": {"columns": []}}
    workflow = {"statuses": None, "transitions": None}

    result = evaluate_board_governance(configuration, workflow)

    assert result["overall"] == "fail"
    assert any(finding["code"] == "no_board_columns" for finding in result["findings"])


def test_healthy_configuration_has_no_error_findings() -> None:
    """A coherent board/workflow pair should pass the read-only checks."""
    configuration = {
        "columnConfig": {
            "constraintType": "none",
            "columns": [
                {"name": "To Do", "statuses": [{"id": "1"}]},
                {"name": "Done", "statuses": [{"id": "2"}]},
            ],
        }
    }
    workflow = {
        "statuses": [{"statusReference": "1"}, {"statusReference": "2"}],
        "transitions": [{"id": "10", "toStatusReference": "2"}],
    }

    result = evaluate_board_governance(configuration, workflow)

    assert result["overall"] == "pass"
    assert not [
        finding for finding in result["findings"] if finding["severity"] == "error"
    ]
