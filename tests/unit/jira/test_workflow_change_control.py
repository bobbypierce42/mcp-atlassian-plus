"""Tests for workflow snapshot normalization and diffs."""

from typing import Any

from mcp_atlassian.jira.workflow_change_control import (
    build_change_result,
    classify_workflow_divergence,
    diff_candidate_payload,
    diff_workflow_payload,
    normalize_workflow_payload,
    unsupported_workflow_rule_keys,
    workflow_hash,
)
from tests.fixtures.jira_workflow_admin import canonical_workflow_graph


def test_candidate_diff_ignores_server_fields_omitted_by_update_payload() -> None:
    """Candidate comparison does not turn omitted read metadata into removals."""
    current = {"id": "workflow-1", "name": "Delivery", "version": {"versionNumber": 1}}
    candidate = {"id": "workflow-1", "version": {"versionNumber": 1}}

    assert diff_candidate_payload(current, candidate) == []


def test_candidate_diff_reports_top_level_status_changes() -> None:
    """Workflow apply diffs statuses as well as the workflow graph."""
    current = {"statuses": [{"statusReference": "todo"}], "workflows": []}
    candidate = {"statuses": [{"statusReference": "done"}], "workflows": []}

    changes = diff_candidate_payload(current, candidate)

    assert changes[0]["path"] == "/statuses/0/statusReference"


def test_identical_workflow_has_empty_diff() -> None:
    """An unchanged workflow must not produce a change operation."""
    payload = {"transitions": [{"id": "10", "actions": [{"field": "x"}]}]}

    assert diff_workflow_payload(payload, payload) == []


def test_normalization_is_deterministic_for_nested_object_keys() -> None:
    """Object key order must not change a workflow snapshot hash."""
    first = {"version": {"versionNumber": 2, "id": "v2"}, "name": "Test"}
    second = {"name": "Test", "version": {"id": "v2", "versionNumber": 2}}

    assert normalize_workflow_payload(first) == normalize_workflow_payload(second)
    assert workflow_hash(first) == workflow_hash(second)


def test_transition_and_rule_order_is_canonicalized_by_identity() -> None:
    """Graph list order is cosmetic when item identities are unchanged."""
    payload = {
        "transitions": [
            {
                "id": "10",
                "validators": [
                    {"ruleKey": "first"},
                    {"ruleKey": "second"},
                ],
            },
            {"id": "11", "validators": [{"ruleKey": "second"}]},
        ]
    }

    result = normalize_workflow_payload(payload)

    assert [item["id"] for item in result["transitions"]] == ["10", "11"]
    assert [
        validator["ruleKey"] for validator in result["transitions"][0]["validators"]
    ] == ["first", "second"]


def test_unknown_rule_fields_survive_normalization() -> None:
    """Normalization must not discard future or app-specific rule fields."""
    payload = {
        "transitions": [
            {
                "id": "10",
                "conditions": [{"ruleKey": "future", "newField": {"enabled": True}}],
            }
        ]
    }

    assert normalize_workflow_payload(payload) == payload


def test_diff_reports_nested_json_paths_and_change_types() -> None:
    """Diffs must identify additions, removals, and replacements."""
    before = {"name": "Old", "transitions": [{"id": "10"}], "removed": True}
    after = {"name": "New", "transitions": [{"id": "11"}], "added": True}

    result = diff_workflow_payload(before, after)

    assert result == [
        {"operation": "add", "path": "/added", "value": True},
        {"operation": "replace", "path": "/name", "before": "Old", "after": "New"},
        {"operation": "remove", "path": "/removed", "value": True},
        {
            "operation": "replace",
            "path": "/transitions/0/id",
            "before": "10",
            "after": "11",
        },
    ]


def test_change_result_marks_noop_as_not_written() -> None:
    """A no-op result must communicate that no Jira write was performed."""
    payload = {"name": "Same"}

    result = build_change_result("workflow-1", payload, payload)

    assert result["write_performed"] is False
    assert result["diff"] == []
    assert result["before_hash"] == result["after_hash"]


def test_candidate_diff_removes_trailing_list_items_individually() -> None:
    """Candidate list shortening must produce element-level removals."""
    changes = diff_candidate_payload(
        {"validators": [{"ruleKey": "first"}, {"ruleKey": "second"}]},
        {"validators": [{"ruleKey": "first"}]},
    )

    assert changes == [
        {
            "operation": "remove",
            "path": "/validators/1",
            "value": {"ruleKey": "second"},
        }
    ]


def test_shuffled_workflow_has_no_substantive_diff() -> None:
    """WI-04: status and transition order must not create replacements."""
    before = canonical_workflow_graph()
    after = canonical_workflow_graph()
    after["statuses"] = list(reversed(after["statuses"]))
    after["transitions"] = list(reversed(after["transitions"]))
    after["transitions"][0]["validators"] = list(
        reversed(after["transitions"][0]["validators"])
    )

    result = classify_workflow_divergence(before, after)

    assert result["substantive_divergence"] == []
    assert result["cosmetic_divergence"]


def test_rule_ids_do_not_change_workflow_hash() -> None:
    """WI-06: server-regenerated rule IDs are excluded from hashes."""
    first = canonical_workflow_graph()
    second = canonical_workflow_graph()
    second["transitions"][0]["validators"][0]["id"] = "new-validator-id"
    second["transitions"][0]["actions"][0]["id"] = "new-action-id"

    assert workflow_hash(first) == workflow_hash(second)


def test_empty_top_level_statuses_mean_reuse_for_candidate_diff() -> None:
    """WI-01: an empty status list must not mean delete every status."""
    current = {"statuses": [{"id": "10200"}], "workflows": []}
    candidate: dict[str, Any] = {"statuses": [], "workflows": []}

    assert diff_candidate_payload(current, candidate) == []


def test_unsupported_rule_keys_are_deterministic() -> None:
    """Explicit candidate rule keys must be checked against Jira capabilities."""
    payload = {
        "workflows": [
            {
                "transitions": [
                    {
                        "validators": [
                            {"ruleKey": "app:z-unsupported"},
                            {"ruleKey": "app:a-unsupported"},
                        ]
                    },
                    {"actions": [{"ruleKey": "app:supported"}]},
                ]
            }
        ]
    }
    capabilities = {"systemRules": [{"ruleKey": "app:supported"}]}

    assert unsupported_workflow_rule_keys(payload, capabilities) == [
        "app:a-unsupported",
        "app:z-unsupported",
    ]
