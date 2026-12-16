"""Recorded Jira workflow-administration fixtures.

These fixtures deliberately contain only synthetic identifiers and rule data.
They represent the shape observed from Jira Cloud without depending on a live
tenant or credentials.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def canonical_status_inventory() -> list[dict[str, Any]]:
    """Return the recorded status inventory with stable string IDs."""
    return deepcopy(
        [
            {
                "id": "10200",
                "name": "Backlog",
                "statusCategory": "new",
                "scope": {"type": "GLOBAL"},
                "description": "",
            },
            {
                "id": "3",
                "name": "In Progress",
                "statusCategory": "indeterminate",
                "scope": {"type": "GLOBAL"},
                "description": "",
            },
            {
                "id": "10502",
                "name": "Done",
                "statusCategory": "done",
                "scope": {"type": "GLOBAL"},
                "description": "",
            },
            {
                "id": "12163",
                "name": "Triage",
                "statusCategory": "new",
                "scope": {"type": "GLOBAL"},
                "description": (
                    "Initial intake to assess whether the work is valid, needed, "
                    "and actionable."
                ),
            },
            {
                "id": "10002",
                "name": "To Do",
                "statusCategory": "new",
                "scope": {"type": "GLOBAL"},
                "description": "",
            },
            {
                "id": "10001",
                "name": "Code Review",
                "statusCategory": "indeterminate",
                "scope": {"type": "GLOBAL"},
                "description": "",
            },
            {
                "id": "10600",
                "name": "Blocked",
                "statusCategory": "indeterminate",
                "scope": {"type": "GLOBAL"},
                "description": "",
            },
            {
                "id": "12388",
                "name": "Deployed",
                "statusCategory": "indeterminate",
                "scope": {"type": "GLOBAL"},
                "description": (
                    "Code is deployed to production but not active due to feature "
                    "flags or other controls"
                ),
            },
            {
                "id": "10101",
                "name": "Rejected",
                "statusCategory": "done",
                "scope": {"type": "GLOBAL"},
                "description": "",
            },
        ]
    )


def canonical_workflow_graph() -> dict[str, Any]:
    """Return a complete synthetic workflow graph with native rule coverage."""
    return deepcopy(
        {
            "id": "workflow-1",
            "name": "Delivery",
            "description": "Recorded workflow fixture",
            "isEditable": True,
            "scope": {"type": "GLOBAL"},
            "version": {"id": "workflow-version-17", "versionNumber": 17},
            "startPointLayout": {"x": 0, "y": 0},
            "statuses": [
                {
                    "layout": {"x": 0, "y": 0},
                    "properties": {},
                    "statusReference": "10200",
                },
                {
                    "layout": {"x": 200, "y": 0},
                    "properties": {},
                    "statusReference": "3",
                },
                {
                    "layout": {"x": 400, "y": 0},
                    "properties": {},
                    "statusReference": "10502",
                },
                {
                    "layout": {"x": 200, "y": 160},
                    "properties": {},
                    "statusReference": "10600",
                },
            ],
            "transitions": [
                {
                    "id": "10",
                    "name": "Start",
                    "description": "Begin work",
                    "type": "DIRECTED",
                    "toStatusReference": "3",
                    "links": [],
                    "properties": {},
                    "conditions": {
                        "operation": "ALL",
                        "conditions": [],
                        "conditionGroups": [],
                    },
                    "validators": [
                        {
                            "id": "volatile-validator-10",
                            "ruleKey": "system:previous-status-validator",
                            "parameters": {
                                "previousStatusIds": "10200",
                                "mostRecentStatusOnly": "true",
                            },
                        }
                    ],
                    "actions": [
                        {
                            "id": "volatile-action-10",
                            "ruleKey": "system:update-field",
                            "parameters": {
                                "field": "summary",
                                "value": "Started",
                                "mode": "replace",
                            },
                        }
                    ],
                    "triggers": [],
                },
                {
                    "id": "20",
                    "name": "Block",
                    "description": "Move work to blocked",
                    "type": "DIRECTED",
                    "toStatusReference": "10600",
                    "links": [],
                    "properties": {},
                    "conditions": {
                        "operation": "ALL",
                        "conditions": [],
                        "conditionGroups": [],
                    },
                    "validators": [],
                    "actions": [],
                    "triggers": [
                        {
                            "id": "volatile-trigger-20",
                            "ruleKey": "system:development-triggers",
                            "parameters": {
                                "type": "com.atlassian.jira.plugins.jira-development-integration-plugin:branch-created-trigger"
                            },
                        }
                    ],
                },
                {
                    "id": "30",
                    "name": "Complete",
                    "description": "Finish work",
                    "type": "DIRECTED",
                    "toStatusReference": "10502",
                    "links": [],
                    "properties": {},
                    "conditions": {
                        "operation": "ALL",
                        "conditions": [],
                        "conditionGroups": [],
                    },
                    "validators": [],
                    "actions": [],
                    "triggers": [],
                },
            ],
        }
    )


def canonical_workflow_snapshot() -> dict[str, Any]:
    """Return the complete read snapshot used by server tests."""
    return {
        "workflow": canonical_workflow_graph(),
        "statuses": canonical_status_inventory(),
    }


def known_good_update_payload() -> dict[str, Any]:
    """Return a graph-only update that reuses the existing statuses."""
    return {"statuses": [], "workflows": [canonical_workflow_graph()]}


def malformed_update_payloads() -> dict[str, dict[str, Any]]:
    """Return the recorded wrapper-level failing shapes."""
    graph = canonical_workflow_graph()
    return {
        "missing_statuses": {"workflows": [graph]},
        "reference_only": {
            "statuses": [{"id": "10200", "statusReference": "10200"}],
            "workflows": [graph],
        },
        "read_category": {
            "statuses": [
                {
                    "id": "10200",
                    "statusReference": "10200",
                    "name": "Backlog",
                    "statusCategory": "new",
                }
            ],
            "workflows": [graph],
        },
    }
