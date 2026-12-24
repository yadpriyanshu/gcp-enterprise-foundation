"""Tells changes made outside Terraform apart from configuration that is not deployed yet."""

from typing import Any

Change = dict[str, Any]
QUIET = (["no-op"], ["read"])


def _moved(change: Change) -> set[str]:
    """Names of the attributes that a change alters. Values are never returned."""
    before, after = change.get("before") or {}, change.get("after") or {}
    unknown = change.get("after_unknown") or {}
    known = {key for key in {*before, *after} if before.get(key) != after.get(key)}
    return known | {key for key, value in unknown.items() if value}


def classify(document: dict[str, Any]) -> tuple[list[Change], list[Change]]:
    """Split what a plan would change into drift and changes that wait for a deployment.

    Terraform also reports attributes that Google fills in by itself. They matter only when the
    plan would change the same attribute back.
    """
    outside = {
        item["address"]: item["change"]
        for item in document.get("resource_drift", [])
        if item["change"]["actions"] not in QUIET
    }
    drifted: list[Change] = []
    pending: list[Change] = []
    for item in document.get("resource_changes", []):
        planned, seen = item["change"], outside.get(item["address"])
        if planned["actions"] in QUIET:
            continue
        gone = seen is not None and "delete" in seen["actions"]
        same = seen is not None and bool(_moved(seen) & _moved(planned))
        entry = {"address": item["address"], "actions": planned["actions"]}
        (drifted if gone or same else pending).append(entry)
    return drifted, pending


def drift_result(
    root: str,
    status: str,
    drifted: list[Change] | None = None,
    pending: list[Change] | None = None,
    policy: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "root": root,
        "status": status,
        "drifted": drifted or [],
        "pending": pending or [],
        "policy": policy or [],
    }
