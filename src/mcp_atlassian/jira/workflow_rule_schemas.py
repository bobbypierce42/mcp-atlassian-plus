"""Curated schemas for Jira's documented native workflow rules."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

_BOOLEAN_VALUES = ["true", "false"]
_COMPARATORS = [">", ">=", "=", "<=", "<", "!="]
_SCHEMA_CATALOG: dict[str, dict[str, Any]] = {
    "system:update-field": {
        "source": "Atlassian",
        "rule_type": "Function",
        "parameters": [
            {
                "name": "field",
                "type": "string",
                "cardinality": "single",
                "required": True,
            },
            {
                "name": "value",
                "type": "string",
                "cardinality": "single",
                "required": True,
            },
            {
                "name": "mode",
                "type": "string",
                "cardinality": "single",
                "allowed_values": ["append", "replace"],
            },
        ],
    },
    "system:previous-status-validator": {
        "source": "Atlassian",
        "rule_type": "Validator",
        "parameters": [
            {
                "name": "previousStatusIds",
                "type": "comma-separated-string",
                "cardinality": "single",
                "max_items": 1,
                "description": "Jira currently accepts one previous status ID.",
            },
            {
                "name": "mostRecentStatusOnly",
                "type": "boolean-string",
                "cardinality": "single",
                "allowed_values": _BOOLEAN_VALUES,
            },
        ],
    },
    "system:previous-status-condition": {
        "source": "Atlassian",
        "rule_type": "Condition",
        "parameters": [
            {
                "name": "previousStatusIds",
                "type": "comma-separated-string",
                "cardinality": "single",
                "max_items": 1,
            },
            {
                "name": "not",
                "type": "boolean-string",
                "cardinality": "single",
                "allowed_values": _BOOLEAN_VALUES,
            },
            {
                "name": "mostRecentStatusOnly",
                "type": "boolean-string",
                "cardinality": "single",
                "allowed_values": _BOOLEAN_VALUES,
            },
            {
                "name": "includeCurrentStatus",
                "type": "boolean-string",
                "cardinality": "single",
                "allowed_values": _BOOLEAN_VALUES,
            },
            {
                "name": "ignoreLoopTransitions",
                "type": "boolean-string",
                "cardinality": "single",
                "allowed_values": _BOOLEAN_VALUES,
            },
        ],
    },
    "system:check-field-value": {
        "source": "Atlassian",
        "rule_type": "Condition",
        "parameters": [
            {
                "name": "fieldId",
                "type": "string",
                "cardinality": "single",
                "required": True,
            },
            {
                "name": "fieldValue",
                "type": "json-array-string",
                "cardinality": "single",
                "required": True,
            },
            {
                "name": "comparator",
                "type": "string",
                "cardinality": "single",
                "allowed_values": _COMPARATORS,
            },
            {
                "name": "comparisonType",
                "type": "string",
                "cardinality": "single",
                "allowed_values": [
                    "STRING",
                    "NUMBER",
                    "DATE",
                    "DATE_WITHOUT_TIME",
                    "OPTIONID",
                ],
            },
        ],
    },
    "system:validate-field-value": {
        "source": "Atlassian",
        "rule_type": "Validator",
        "parameters": [
            {
                "name": "ruleType",
                "type": "string",
                "cardinality": "single",
                "allowed_values": [
                    "fieldRequired",
                    "fieldChanged",
                    "fieldHasSingleValue",
                    "fieldMatchesRegularExpression",
                    "dateFieldComparison",
                    "windowDateComparison",
                ],
            },
            {"name": "fieldKey", "type": "string", "cardinality": "single"},
            {"name": "fieldsRequired", "type": "string", "cardinality": "single"},
            {
                "name": "ignoreContext",
                "type": "boolean-string",
                "cardinality": "single",
                "allowed_values": _BOOLEAN_VALUES,
            },
            {
                "name": "excludeSubtasks",
                "type": "boolean-string",
                "cardinality": "single",
                "allowed_values": _BOOLEAN_VALUES,
            },
            {
                "name": "errorMessage",
                "type": "string",
                "cardinality": "single",
                "required": False,
            },
        ],
    },
    "system:parent-or-child-blocking-validator": {
        "source": "Atlassian",
        "rule_type": "Validator",
        "parameters": [
            {
                "name": "blocker",
                "type": "string",
                "cardinality": "single",
                "allowed_values": ["PARENT"],
            },
            {
                "name": "statusIds",
                "type": "comma-separated-string",
                "cardinality": "many",
            },
        ],
    },
    "system:parent-or-child-blocking-condition": {
        "source": "Atlassian",
        "rule_type": "Condition",
        "parameters": [
            {
                "name": "blocker",
                "type": "string",
                "cardinality": "single",
                "allowed_values": ["CHILD"],
            },
            {
                "name": "statusIds",
                "type": "comma-separated-string",
                "cardinality": "many",
            },
        ],
    },
    "system:separation-of-duties": {
        "source": "Atlassian",
        "rule_type": "Condition",
        "parameters": [
            {
                "name": "fromStatusId",
                "type": "string",
                "cardinality": "single",
                "required": True,
            },
            {
                "name": "toStatusId",
                "type": "string",
                "cardinality": "single",
                "required": True,
            },
        ],
    },
    "system:development-triggers": {
        "source": "Atlassian",
        "rule_type": "Trigger",
        "parameters": [
            {
                "name": "type",
                "type": "string",
                "cardinality": "single",
                "allowed_values": "returned by Jira triggerRules.availableTypes",
            }
        ],
    },
}


def workflow_rule_schemas(rule_keys: list[str] | None = None) -> dict[str, Any]:
    """Return documented parameter metadata without probing Jira."""
    selected = sorted(set(rule_keys or _SCHEMA_CATALOG))
    rules: list[dict[str, Any]] = []
    for rule_key in selected:
        schema = deepcopy(_SCHEMA_CATALOG.get(rule_key))
        if schema is None:
            rules.append(
                {
                    "ruleKey": rule_key,
                    "known": False,
                    "parameters": [],
                    "note": (
                        "Jira capabilities do not expose a parameter schema for "
                        "this rule."
                    ),
                }
            )
            continue
        schema["ruleKey"] = rule_key
        schema["known"] = True
        rules.append(schema)
    return {"rules": rules}
