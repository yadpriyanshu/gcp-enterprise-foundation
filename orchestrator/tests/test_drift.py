"""Drift detection with real Terraform against the local fake Google Cloud."""

import json
from typing import Any

import pytest
from harness import INTERFACE, STATE, Harness, needs_tools

from foundationctl.drift import classify
from foundationctl.pipeline import PipelineError

LOCK = "customer-a-stat-x1-state/hierarchy/default.tflock"
SAVED = "customer-a-stat-x1-plans/hierarchy/gh-{}/drift.json"


def scan(h: Harness, run_id: str = "9", root: str = "hierarchy", **changes: Any) -> dict[str, Any]:
    """Scan as the plan account, which may not write state."""
    h.gcs.fail_writes_to = "-state/"
    try:
        return h.pipeline(run_id, root, waits=(0,), **changes).drift()
    finally:
        h.gcs.fail_writes_to = None


def folder(h: Harness, title: str) -> str:
    return next(name for name, f in h.gcs.folders.items() if f["displayName"] == title)


@needs_tools
def test_finds_changed_and_deleted_resources(real: Harness) -> None:
    assert scan(real)["status"] == "NOT_DEPLOYED"
    real.deploy("1")
    assert scan(real, "2") == {
        "root": "hierarchy",
        "status": "CLEAN",
        "drifted": [],
        "pending": [],
        "policy": [],
    }
    assert SAVED.format("2") not in real.gcs.objects

    before = {key: value for key, value in real.gcs.objects.items() if "-plans/" not in key}
    real.gcs.folders[folder(real, "Production")]["displayName"] = "Renamed by hand"
    del real.gcs.folders[folder(real, "Sandbox")]
    found = scan(real, "3")
    assert found["status"] == "DRIFTED"
    assert sorted(item["actions"][0] for item in found["drifted"]) == ["create", "update"]
    assert found["pending"] == []
    assert "Renamed by hand" not in json.dumps(found), "values stay in the customer's bucket"
    after = {key: value for key, value in real.gcs.objects.items() if "-plans/" not in key}
    assert after == before, "a scan changes no state, interface or record"
    assert "Renamed by hand" in {f["displayName"] for f in real.gcs.folders.values()}

    # Nothing that a scan leaves behind can be applied.
    assert SAVED.format("3") in real.gcs.objects
    with pytest.raises(PipelineError, match="never stored"):
        real.pipeline("3").apply("0" * 64, ["reviewer"])


@needs_tools
def test_undeployed_configuration_is_not_drift(real: Harness) -> None:
    real.deploy("1")
    real.configure("hierarchy", {"display_names": {"production": "Live"}})
    found = scan(real)
    assert found["status"] == "PENDING"
    assert [item["actions"] for item in found["pending"]] == [["update"]]
    assert found["drifted"] == []


@needs_tools
def test_running_deployment_is_never_mistaken_for_a_clean_root(real: Harness) -> None:
    real.deploy("1")
    real.gcs.objects[LOCK] = (b"{}", 1)
    with pytest.raises(PipelineError, match="left a lock behind"):
        scan(real)


@needs_tools
def test_half_deployed_root_is_still_checked(real: Harness) -> None:
    real.deploy("1")
    del real.gcs.objects[INTERFACE]
    assert scan(real)["status"] == "CLEAN"
    del real.gcs.objects[STATE]
    with pytest.raises(PipelineError, match="no state file"):
        scan(real)


@needs_tools
def test_broken_rule_is_found_without_any_change(
    real: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    real.deploy("1")
    monkeypatch.setattr("foundationctl.pipeline.policy_failures", lambda *_: ["[RULE] broken"])
    found = scan(real)
    assert (found["status"], found["policy"]) == ("DRIFTED", ["[RULE] broken"])
    real.configure("hierarchy", {"display_names": {"production": "Live"}})
    assert scan(real, "10")["status"] == "PENDING"


def change(actions: list[str], before: Any, after: Any, **more: Any) -> dict[str, Any]:
    return {
        "address": "a.b",
        "change": {"actions": actions, "before": before, "after": after, **more},
    }


@pytest.mark.parametrize(
    ("outside", "planned", "drifted"),
    [
        # Changed outside, and the plan would change the same attribute back.
        (change(["update"], {"x": 1}, {"x": 2}), change(["update"], {"x": 2}, {"x": 1}), True),
        (change(["delete"], {"x": 1}, None), change(["create"], None, {"x": 1}), True),
        # Google filled in one attribute while configuration changed another.
        (
            change(["update"], {"x": 1, "etag": "a"}, {"x": 1, "etag": "b"}),
            change(["update"], {"x": 1, "etag": "b"}, {"x": 2, "etag": "b"}),
            False,
        ),
        (None, change(["update"], {"x": 1}, {"x": 2}), False),
        (
            change(["update"], {"x": 1}, {"x": 2}),
            change(["update"], {"x": 2}, {}, after_unknown={"x": True}),
            True,
        ),
    ],
)
def test_classification(outside: Any, planned: Any, drifted: bool) -> None:
    document = {"resource_drift": [outside] if outside else [], "resource_changes": [planned]}
    entry = [{"address": "a.b", "actions": planned["change"]["actions"]}]
    assert classify(document) == ((entry, []) if drifted else ([], entry))


def test_harmless_differences_are_ignored() -> None:
    quiet = change(["no-op"], {"etag": "b"}, {"etag": "b"})
    seen = change(["update"], {"etag": "a"}, {"etag": "b"})
    assert classify({"resource_drift": [seen], "resource_changes": [quiet]}) == ([], [])
