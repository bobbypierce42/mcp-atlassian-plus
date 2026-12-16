"""Read-only Agile board/workflow governance checks."""

from __future__ import annotations

from typing import Any


def evaluate_board_governance(
    board_configuration: dict[str, Any],
    workflow: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate a board configuration against deterministic governance rules."""
    findings: list[dict[str, Any]] = []
    column_config = board_configuration.get("columnConfig", {})
    columns = (
        column_config.get("columns", []) if isinstance(column_config, dict) else []
    )

    if not isinstance(columns, list) or not columns:
        findings.append(
            {
                "code": "no_board_columns",
                "severity": "error",
                "message": "The board has no readable column configuration.",
            }
        )
        columns = []

    mapped_statuses: list[str] = []
    for column in columns:
        if not isinstance(column, dict):
            findings.append(
                {
                    "code": "invalid_column_entry",
                    "severity": "error",
                    "message": "A board column entry is not an object.",
                }
            )
            continue
        statuses = column.get("statuses", [])
        if not isinstance(statuses, list):
            findings.append(
                {
                    "code": "invalid_status_mapping",
                    "severity": "error",
                    "message": (
                        f"Column {column.get('name', '<unnamed>')} has no status list."
                    ),
                }
            )
            continue
        for status in statuses:
            if not isinstance(status, dict) or status.get("id") is None:
                findings.append(
                    {
                        "code": "invalid_status_mapping",
                        "severity": "error",
                        "message": "A board status mapping is missing an ID.",
                    }
                )
                continue
            mapped_statuses.append(str(status["id"]))

        minimum = column.get("min")
        maximum = column.get("max")
        if isinstance(minimum, int) and isinstance(maximum, int) and maximum < minimum:
            findings.append(
                {
                    "code": "invalid_wip_bounds",
                    "severity": "error",
                    "message": (
                        f"Column {column.get('name', '<unnamed>')} has max below min."
                    ),
                    "details": {"min": minimum, "max": maximum},
                }
            )

    duplicate_statuses = sorted(
        status_id
        for status_id in set(mapped_statuses)
        if mapped_statuses.count(status_id) > 1
    )
    if duplicate_statuses:
        findings.append(
            {
                "code": "duplicate_status_mapping",
                "severity": "error",
                "message": "A status is mapped to more than one board column.",
                "details": {"statusIds": duplicate_statuses},
            }
        )

    constraint_type = (
        column_config.get("constraintType") if isinstance(column_config, dict) else None
    )
    if constraint_type not in {None, "none", "issueCount", "issueCountExclSubs"}:
        findings.append(
            {
                "code": "unsupported_constraint_type",
                "severity": "warning",
                "message": (
                    f"Board constraint type {constraint_type!r} is not recognized."
                ),
            }
        )

    if workflow is not None:
        workflow_statuses: set[str] = set()
        raw_statuses = workflow.get("statuses")
        for status in raw_statuses if isinstance(raw_statuses, list) else []:
            if not isinstance(status, dict):
                continue
            status_reference = status.get("statusReference")
            if status_reference is None:
                status_reference = status.get("id")
            if status_reference is not None:
                workflow_statuses.add(str(status_reference))
        for status_id in sorted(workflow_statuses - set(mapped_statuses)):
            findings.append(
                {
                    "code": "workflow_status_not_mapped",
                    "severity": "warning",
                    "message": (
                        f"Workflow status {status_id} is not mapped to a board column."
                    ),
                    "details": {"statusId": status_id},
                }
            )
        raw_transitions = workflow.get("transitions")
        for transition in raw_transitions if isinstance(raw_transitions, list) else []:
            if not isinstance(transition, dict):
                continue
            target = transition.get("toStatusReference")
            if target is not None and str(target) not in workflow_statuses:
                findings.append(
                    {
                        "code": "transition_target_missing",
                        "severity": "error",
                        "message": (
                            f"Transition {transition.get('id', '<unknown>')} "
                            "targets an unknown status."
                        ),
                        "details": {"target": str(target)},
                    }
                )

    errors = [finding for finding in findings if finding["severity"] == "error"]
    warnings = [finding for finding in findings if finding["severity"] == "warning"]
    overall = "fail" if errors else "warn" if warnings else "pass"
    return {
        "overall": overall,
        "findings": findings,
        "mapped_status_ids": sorted(set(mapped_statuses)),
        "unsupported": [
            "Native board column, WIP, estimation, ranking, and quick-filter "
            "definition writes are not exposed by the official board API."
        ],
    }
