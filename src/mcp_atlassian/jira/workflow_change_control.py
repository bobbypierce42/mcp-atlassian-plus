"""Deterministic workflow snapshots, diffs, and change summaries."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any


def normalize_workflow_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return a deterministic, lossless JSON-compatible workflow payload.

    Object keys are sorted recursively. Lists are deliberately left in their
    original order because workflow graph order can be meaningful for Jira and
    installed workflow rules.
    """
    if not isinstance(payload, Mapping):
        raise TypeError("Workflow payload must be a JSON object")
    normalized = _normalize_value(payload)
    if not isinstance(normalized, dict):
        raise TypeError("Workflow payload must normalize to a JSON object")
    return normalized


def workflow_hash(payload: Mapping[str, Any]) -> str:
    """Return a stable SHA-256 hash for a normalized workflow payload."""
    normalized = normalize_workflow_payload(payload)
    encoded = json.dumps(
        normalized,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def diff_workflow_payload(
    before: Mapping[str, Any], after: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Return stable add/remove/replace operations between two payloads."""
    normalized_before = normalize_workflow_payload(before)
    normalized_after = normalize_workflow_payload(after)
    changes: list[dict[str, Any]] = []
    _diff_values(normalized_before, normalized_after, "", changes)
    return changes


def diff_candidate_payload(
    current: Mapping[str, Any], candidate: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Diff only fields explicitly supplied by a complete candidate payload.

    Jira read responses contain server-managed metadata that is not accepted or
    returned by every update representation. A candidate is still validated as
    complete before use, but omitted read-only fields must not create false
    changes or false verification failures.
    """
    normalized_current = normalize_workflow_payload(current)
    normalized_candidate = normalize_workflow_payload(candidate)
    changes: list[dict[str, Any]] = []
    _diff_candidate_values(normalized_current, normalized_candidate, "", changes)
    return changes


def build_change_result(
    target: str,
    before: Mapping[str, Any],
    after: Mapping[str, Any],
    *,
    validation: Mapping[str, Any] | None = None,
    write_performed: bool = False,
    verification: Mapping[str, Any] | None = None,
    error: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the structured result shared by workflow change tools."""
    changes = diff_workflow_payload(before, after)
    result: dict[str, Any] = {
        "target": target,
        "before_hash": workflow_hash(before),
        "after_hash": workflow_hash(after),
        "diff": changes,
        "write_performed": write_performed,
        "change_counts": {
            "add": sum(change["operation"] == "add" for change in changes),
            "remove": sum(change["operation"] == "remove" for change in changes),
            "replace": sum(change["operation"] == "replace" for change in changes),
        },
    }
    if validation is not None:
        result["validation"] = dict(validation)
    if verification is not None:
        result["verification"] = dict(verification)
    if error is not None:
        result["error"] = dict(error)
    return result


def build_candidate_change_result(
    target: str,
    current: Mapping[str, Any],
    candidate: Mapping[str, Any],
    *,
    validation: Mapping[str, Any] | None = None,
    write_performed: bool = False,
    verification: Mapping[str, Any] | None = None,
    error: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a change result using candidate-owned fields for comparison."""
    changes = diff_candidate_payload(current, candidate)
    result: dict[str, Any] = {
        "target": target,
        "before_hash": workflow_hash(current),
        "after_hash": workflow_hash(candidate),
        "diff": changes,
        "write_performed": write_performed,
        "change_counts": {
            "add": sum(change["operation"] == "add" for change in changes),
            "remove": sum(change["operation"] == "remove" for change in changes),
            "replace": sum(change["operation"] == "replace" for change in changes),
        },
    }
    if validation is not None:
        result["validation"] = dict(validation)
    if verification is not None:
        result["verification"] = dict(verification)
    if error is not None:
        result["error"] = dict(error)
    return result


def workflow_rule_keys(payload: Mapping[str, Any]) -> set[str]:
    """Collect explicit Jira rule keys without discarding opaque rule fields."""
    keys: set[str] = set()

    def visit(value: Any) -> None:
        if isinstance(value, Mapping):
            rule_key = value.get("ruleKey")
            if isinstance(rule_key, str) and rule_key.strip():
                keys.add(rule_key)
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(payload)
    return keys


def supported_workflow_rule_keys(capabilities: Mapping[str, Any]) -> set[str]:
    """Collect the rule keys advertised by Jira's capabilities response."""
    return workflow_rule_keys(capabilities)


def unsupported_workflow_rule_keys(
    payload: Mapping[str, Any], capabilities: Mapping[str, Any]
) -> list[str]:
    """Return explicit candidate rule keys not advertised by Jira."""
    return sorted(
        workflow_rule_keys(payload) - supported_workflow_rule_keys(capabilities)
    )


def _normalize_value(value: Any) -> Any:
    """Normalize nested mappings without changing list order."""
    if isinstance(value, Mapping):
        return {
            str(key): _normalize_value(value[key])
            for key in sorted(value, key=lambda item: str(item))
        }
    if isinstance(value, list):
        return [_normalize_value(item) for item in value]
    if isinstance(value, tuple):
        return [_normalize_value(item) for item in value]
    return value


def _diff_values(
    before: Any,
    after: Any,
    path: str,
    changes: list[dict[str, Any]],
) -> None:
    """Append deterministic recursive diff operations to ``changes``."""
    if isinstance(before, dict) and isinstance(after, dict):
        keys = sorted(set(before) | set(after))
        for key in keys:
            child_path = f"{path}/{_escape_json_pointer(str(key))}"
            if key not in before:
                changes.append(
                    {"operation": "add", "path": child_path, "value": after[key]}
                )
            elif key not in after:
                changes.append(
                    {"operation": "remove", "path": child_path, "value": before[key]}
                )
            else:
                _diff_values(before[key], after[key], child_path, changes)
        return

    if isinstance(before, list) and isinstance(after, list):
        shared_length = min(len(before), len(after))
        for index in range(shared_length):
            _diff_values(before[index], after[index], f"{path}/{index}", changes)
        for index in range(shared_length, len(after)):
            changes.append(
                {"operation": "add", "path": f"{path}/{index}", "value": after[index]}
            )
        for index in range(shared_length, len(before)):
            changes.append(
                {
                    "operation": "remove",
                    "path": f"{path}/{index}",
                    "value": before[index],
                }
            )
        return

    if before != after:
        changes.append(
            {
                "operation": "replace",
                "path": path or "/",
                "before": before,
                "after": after,
            }
        )


def _diff_candidate_values(
    current: Any,
    candidate: Any,
    path: str,
    changes: list[dict[str, Any]],
) -> None:
    """Compare candidate-owned fields without removing omitted server fields."""
    if isinstance(candidate, dict):
        if not isinstance(current, dict):
            changes.append(
                {
                    "operation": "replace",
                    "path": path or "/",
                    "before": current,
                    "after": candidate,
                }
            )
            return
        for key in sorted(candidate):
            child_path = f"{path}/{_escape_json_pointer(str(key))}"
            if key not in current:
                changes.append(
                    {"operation": "add", "path": child_path, "value": candidate[key]}
                )
            else:
                _diff_candidate_values(
                    current[key], candidate[key], child_path, changes
                )
        return

    if isinstance(candidate, list):
        if not isinstance(current, list):
            changes.append(
                {
                    "operation": "replace",
                    "path": path or "/",
                    "before": current,
                    "after": candidate,
                }
            )
            return
        shared_length = min(len(current), len(candidate))
        for index in range(shared_length):
            _diff_candidate_values(
                current[index], candidate[index], f"{path}/{index}", changes
            )
        for index in range(shared_length, len(candidate)):
            changes.append(
                {
                    "operation": "add",
                    "path": f"{path}/{index}",
                    "value": candidate[index],
                }
            )
        if len(current) > len(candidate):
            changes.append(
                {
                    "operation": "replace",
                    "path": path or "/",
                    "before": current,
                    "after": candidate,
                }
            )
        return

    if current != candidate:
        changes.append(
            {
                "operation": "replace",
                "path": path or "/",
                "before": current,
                "after": candidate,
            }
        )


def _escape_json_pointer(value: str) -> str:
    """Escape a path segment according to JSON Pointer rules."""
    return value.replace("~", "~0").replace("/", "~1")
