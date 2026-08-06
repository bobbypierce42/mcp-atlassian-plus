"""Deterministic workflow snapshots, identity-keyed diffs, and verification."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Mapping
from typing import Any

_STATUS_CATEGORY_ALIASES = {
    "new": "TODO",
    "indeterminate": "IN_PROGRESS",
    "done": "DONE",
}


def normalize_workflow_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return a deterministic workflow payload without losing rule fields.

    Statuses, transitions, and rule collections are sorted by stable identity.
    Rule IDs are excluded because Jira regenerates them between reads. All
    object keys are sorted recursively and status categories use Jira's write
    vocabulary so read and update representations hash identically.
    """
    if not isinstance(payload, Mapping):
        raise TypeError("Workflow payload must be a JSON object")
    normalized = _normalize_value(payload)
    if not isinstance(normalized, dict):
        raise TypeError("Workflow payload must normalize to a JSON object")
    return normalized


def workflow_hash(payload: Mapping[str, Any]) -> str:
    """Return a stable SHA-256 hash for a normalized workflow payload."""
    encoded = json.dumps(
        normalize_workflow_payload(payload),
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def diff_workflow_payload(
    before: Mapping[str, Any], after: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Return substantive add/remove/replace operations between workflows."""
    normalized_before = normalize_workflow_payload(before)
    normalized_after = normalize_workflow_payload(after)
    changes: list[dict[str, Any]] = []
    _diff_values(normalized_before, normalized_after, "", changes)
    return changes


def diff_candidate_payload(
    current: Mapping[str, Any], candidate: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Diff fields owned by a candidate without false removals.

    An omitted or empty top-level ``statuses`` collection means that the
    existing statuses are reused. A non-empty top-level collection is treated
    as a set of status references, not as a request to replace the global
    status catalog.
    """
    normalized_current = normalize_workflow_payload(current)
    normalized_candidate = normalize_workflow_payload(candidate)
    changes: list[dict[str, Any]] = []
    _diff_candidate_values(normalized_current, normalized_candidate, "", changes)
    return changes


def classify_workflow_divergence(
    before: Mapping[str, Any], after: Mapping[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    """Separate substantive changes from order and regenerated-ID noise."""
    return {
        "substantive_divergence": diff_workflow_payload(before, after),
        "cosmetic_divergence": _cosmetic_divergence(before, after),
    }


def classify_candidate_divergence(
    current: Mapping[str, Any], candidate: Mapping[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    """Classify divergence when the candidate intentionally omits read fields."""
    return {
        "substantive_divergence": diff_candidate_payload(current, candidate),
        "cosmetic_divergence": _cosmetic_divergence(current, candidate),
    }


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
    divergence = classify_workflow_divergence(before, after)
    changes = divergence["substantive_divergence"]
    result: dict[str, Any] = _base_change_result(
        target,
        before,
        after,
        changes,
        divergence["cosmetic_divergence"],
        write_performed=write_performed,
    )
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
    divergence = classify_candidate_divergence(current, candidate)
    changes = divergence["substantive_divergence"]
    result: dict[str, Any] = _base_change_result(
        target,
        current,
        candidate,
        changes,
        divergence["cosmetic_divergence"],
        write_performed=write_performed,
    )
    if validation is not None:
        result["validation"] = dict(validation)
    if verification is not None:
        result["verification"] = dict(verification)
    if error is not None:
        result["error"] = dict(error)
    return result


def workflow_rule_keys(payload: Mapping[str, Any]) -> set[str]:
    """Collect explicit Jira rule keys without discarding opaque fields."""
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
    """Collect rule keys advertised by Jira's capabilities response."""
    return workflow_rule_keys(capabilities)


def unsupported_workflow_rule_keys(
    payload: Mapping[str, Any], capabilities: Mapping[str, Any]
) -> list[str]:
    """Return explicit candidate rule keys not advertised by Jira."""
    return sorted(
        workflow_rule_keys(payload) - supported_workflow_rule_keys(capabilities)
    )


def non_configurable_workflow_rule_keys(
    current: Mapping[str, Any],
    candidate: Mapping[str, Any],
    capabilities: Mapping[str, Any],
) -> list[str]:
    """Return app-owned rule keys whose configuration would change.

    Jira exposes editor URLs for rules owned by Connect applications. A local
    API-token client may preserve such rules, but must not invent or modify
    their app-specific configuration.
    """
    blocked: set[str] = set()
    for collection_name in ("connectRules", "forgeRules", "systemRules"):
        entries = capabilities.get(collection_name)
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if (
                isinstance(entry, Mapping)
                and entry.get("configurable_via_api") is False
            ):
                rule_key = entry.get("ruleKey")
                if isinstance(rule_key, str) and rule_key:
                    blocked.add(rule_key)

    def fingerprints(payload: Mapping[str, Any]) -> dict[str, Counter[str]]:
        result: dict[str, Counter[str]] = defaultdict(Counter)

        def visit(value: Any) -> None:
            if isinstance(value, Mapping):
                rule_key = value.get("ruleKey")
                if isinstance(rule_key, str) and rule_key in blocked:
                    rule_copy = {
                        key: child for key, child in value.items() if key != "id"
                    }
                    fingerprint = json.dumps(
                        normalize_workflow_payload(rule_copy),
                        sort_keys=True,
                        ensure_ascii=False,
                    )
                    result[rule_key][fingerprint] += 1
                for child in value.values():
                    visit(child)
            elif isinstance(value, list):
                for child in value:
                    visit(child)

        visit(payload)
        return result

    current_fingerprints = fingerprints(current)
    candidate_fingerprints = fingerprints(candidate)
    return sorted(
        rule_key
        for rule_key in blocked
        if current_fingerprints.get(rule_key, Counter())
        != candidate_fingerprints.get(rule_key, Counter())
    )


def _base_change_result(
    target: str,
    before: Mapping[str, Any],
    after: Mapping[str, Any],
    changes: list[dict[str, Any]],
    cosmetic: list[dict[str, Any]],
    *,
    write_performed: bool,
) -> dict[str, Any]:
    """Build common change-result fields with substantive counts."""
    return {
        "target": target,
        "before_hash": workflow_hash(before),
        "after_hash": workflow_hash(after),
        "diff": changes,
        "substantive_divergence": changes,
        "cosmetic_divergence": cosmetic,
        "write_performed": write_performed,
        "change_counts": {
            "add": sum(change["operation"] == "add" for change in changes),
            "remove": sum(change["operation"] == "remove" for change in changes),
            "replace": sum(change["operation"] == "replace" for change in changes),
        },
    }


def _normalize_value(value: Any, field_name: str | None = None) -> Any:
    """Recursively normalize objects and identity-keyed collections."""
    if isinstance(value, Mapping):
        is_rule = isinstance(value.get("ruleKey"), str)
        normalized: dict[str, Any] = {}
        for key in sorted(value, key=lambda item: str(item)):
            key_string = str(key)
            if is_rule and key_string == "id":
                continue
            child = value[key]
            if key_string == "statusCategory" and isinstance(child, str):
                child = _STATUS_CATEGORY_ALIASES.get(child, child)
            normalized[key_string] = _normalize_value(child, key_string)
        return normalized
    if isinstance(value, list | tuple):
        normalized_items = [_normalize_value(item, field_name) for item in value]
        identity_kind = _identity_kind(field_name)
        if identity_kind is not None:
            return sorted(
                normalized_items,
                key=lambda item: _sort_identity(item, identity_kind),
            )
        return normalized_items
    return value


def _identity_kind(field_name: str | None) -> str | None:
    """Return the identity strategy for a workflow collection field."""
    if field_name in {"statuses"}:
        return "status"
    if field_name == "transitions":
        return "transition"
    if field_name == "workflows":
        return "workflow"
    if field_name in {"actions", "validators", "triggers", "conditions"}:
        return "rule"
    if field_name == "conditionGroups":
        return "condition_group"
    return None


def _identity_key(value: Any, kind: str) -> str:
    """Return a stable identity for a workflow collection item."""
    if not isinstance(value, Mapping):
        return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    if kind == "status":
        reference = value.get("statusReference")
        identifier = value.get("id")
        return f"status:{reference if reference is not None else identifier}"
    if kind == "transition":
        return f"transition:{value.get('id')}"
    if kind == "workflow":
        return f"workflow:{value.get('id', value.get('name'))}"
    if kind == "rule":
        rule_key = value.get("ruleKey", "")
        parameters = _normalize_value(value.get("parameters", {}), "parameters")
        return f"rule:{rule_key}:{json.dumps(parameters, sort_keys=True, default=str)}"
    return json.dumps(_normalize_value(value), sort_keys=True, default=str)


def _sort_identity(value: Any, kind: str) -> tuple[str, str]:
    """Produce a deterministic sortable identity with a JSON tie-breaker."""
    return (
        _identity_key(value, kind),
        json.dumps(value, sort_keys=True, ensure_ascii=False, default=str),
    )


def _diff_values(
    before: Any,
    after: Any,
    path: str,
    changes: list[dict[str, Any]],
) -> None:
    """Append deterministic recursive diff operations to ``changes``."""
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(set(before) | set(after)):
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
        for index in range(min(len(before), len(after))):
            _diff_values(before[index], after[index], f"{path}/{index}", changes)
        for index in range(min(len(before), len(after)), len(after)):
            changes.append(
                {"operation": "add", "path": f"{path}/{index}", "value": after[index]}
            )
        for index in range(min(len(before), len(after)), len(before)):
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
    """Compare candidate-owned fields while matching keyed collections."""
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
            if path == "" and key == "statuses" and candidate[key] == []:
                continue
            child_path = f"{path}/{_escape_json_pointer(str(key))}"
            if key not in current:
                changes.append(
                    {"operation": "add", "path": child_path, "value": candidate[key]}
                )
            elif path == "" and key == "statuses":
                _diff_status_references(
                    current[key], candidate[key], child_path, changes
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
        kind = _identity_kind(path.rsplit("/", 1)[-1] if path else None)
        if kind is not None:
            _diff_keyed_lists(current, candidate, path, kind, changes, complete=True)
            return
        for index in range(min(len(current), len(candidate))):
            _diff_candidate_values(
                current[index], candidate[index], f"{path}/{index}", changes
            )
        for index in range(min(len(current), len(candidate)), len(candidate)):
            changes.append(
                {
                    "operation": "add",
                    "path": f"{path}/{index}",
                    "value": candidate[index],
                }
            )
        for index in range(min(len(current), len(candidate)), len(current)):
            changes.append(
                {
                    "operation": "remove",
                    "path": f"{path}/{index}",
                    "value": current[index],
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


def _diff_status_references(
    current: Any,
    candidate: Any,
    path: str,
    changes: list[dict[str, Any]],
) -> None:
    """Compare only supplied top-level status references."""
    if not isinstance(current, list) or not isinstance(candidate, list):
        _diff_candidate_values(current, candidate, path, changes)
        return
    current_keys = [_identity_key(item, "status") for item in current]
    candidate_keys = [_identity_key(item, "status") for item in candidate]
    if len(current) == len(candidate) and sorted(current_keys) != sorted(
        candidate_keys
    ):
        for index, (current_item, candidate_item) in enumerate(
            zip(current, candidate, strict=True)
        ):
            _diff_candidate_values(
                current_item, candidate_item, f"{path}/{index}", changes
            )
        return
    _diff_keyed_lists(current, candidate, path, "status", changes, complete=False)


def _diff_keyed_lists(
    current: list[Any],
    candidate: list[Any],
    path: str,
    kind: str,
    changes: list[dict[str, Any]],
    *,
    complete: bool,
) -> None:
    """Diff two collections by identity, optionally treating candidate as full."""
    current_groups: dict[str, list[Any]] = defaultdict(list)
    candidate_groups: dict[str, list[Any]] = defaultdict(list)
    for item in current:
        current_groups[_identity_key(item, kind)].append(item)
    for item in candidate:
        candidate_groups[_identity_key(item, kind)].append(item)

    keys = sorted(candidate_groups)
    if complete:
        keys = sorted(set(current_groups) | set(candidate_groups))
    for index, key in enumerate(keys):
        current_items = current_groups.get(key, [])
        candidate_items = candidate_groups.get(key, [])
        item_count = max(len(current_items), len(candidate_items))
        for duplicate_index in range(item_count):
            item_path = f"{path}/{index + duplicate_index}"
            if duplicate_index >= len(candidate_items):
                if complete:
                    changes.append(
                        {
                            "operation": "remove",
                            "path": item_path,
                            "value": current_items[duplicate_index],
                        }
                    )
                continue
            if duplicate_index >= len(current_items):
                changes.append(
                    {
                        "operation": "add",
                        "path": item_path,
                        "value": candidate_items[duplicate_index],
                    }
                )
                continue
            _diff_candidate_values(
                current_items[duplicate_index],
                candidate_items[duplicate_index],
                item_path,
                changes,
            )


def _cosmetic_divergence(
    before: Mapping[str, Any], after: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Collect order changes and regenerated rule IDs without marking failure."""
    result: list[dict[str, Any]] = []
    _collect_order_divergence(before, after, "", result)
    _collect_rule_id_divergence(before, after, "", result)
    return result


def _collect_order_divergence(
    before: Any,
    after: Any,
    path: str,
    result: list[dict[str, Any]],
) -> None:
    """Record identity-preserving list reorderings."""
    if isinstance(before, Mapping) and isinstance(after, Mapping):
        for key in sorted(set(before) & set(after)):
            _collect_order_divergence(before[key], after[key], f"{path}/{key}", result)
        return
    if isinstance(before, list) and isinstance(after, list):
        field_name = path.rsplit("/", 1)[-1] if path else None
        kind = _identity_kind(field_name)
        if kind is not None:
            before_keys = [_identity_key(item, kind) for item in before]
            after_keys = [_identity_key(item, kind) for item in after]
            if sorted(before_keys) == sorted(after_keys) and before_keys != after_keys:
                result.append(
                    {
                        "class": "array_order",
                        "path": path or "/",
                        "note": "server canonical order differs from submission order",
                    }
                )
        for index in range(min(len(before), len(after))):
            _collect_order_divergence(
                before[index], after[index], f"{path}/{index}", result
            )


def _collect_rule_id_divergence(
    before: Any,
    after: Any,
    path: str,
    result: list[dict[str, Any]],
) -> None:
    """Record rule IDs that changed while rule content remained equivalent."""
    if isinstance(before, Mapping) and isinstance(after, Mapping):
        if (
            isinstance(before.get("ruleKey"), str)
            and _identity_key(before, "rule") == _identity_key(after, "rule")
            and before.get("id") != after.get("id")
            and (before.get("id") is not None or after.get("id") is not None)
        ):
            result.append(
                {
                    "class": "volatile_id",
                    "path": f"{path}/id" if path else "/id",
                    "note": "Jira regenerates workflow rule IDs between reads",
                }
            )
        for key in sorted(set(before) & set(after)):
            if key != "id":
                _collect_rule_id_divergence(
                    before[key], after[key], f"{path}/{key}", result
                )
        return
    if isinstance(before, list) and isinstance(after, list):
        for index in range(min(len(before), len(after))):
            _collect_rule_id_divergence(
                before[index], after[index], f"{path}/{index}", result
            )


def _escape_json_pointer(value: str) -> str:
    """Escape a path segment according to JSON Pointer rules."""
    return value.replace("~", "~0").replace("/", "~1")
