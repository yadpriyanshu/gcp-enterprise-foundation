"""The real hierarchy root, applied through the pipeline to a fake Resource Manager."""

from typing import Any

import pytest
import yaml
from harness import INTERFACE, STATE, Harness, needs_tools

from foundationctl.pipeline import PipelineError
from foundationctl.terraform import TerraformError

pytestmark = needs_tools
ORGANIZATION = "organizations/123456789012"


def configure(h: Harness, hierarchy: dict[str, Any]) -> None:
    path = h.repo / "customer.yaml"
    document = yaml.safe_load(path.read_text())
    document["spec"]["hierarchy"] = hierarchy
    path.write_text(yaml.safe_dump(document))


def tree(h: Harness) -> dict[str, str]:
    return {f["displayName"]: f["parent"] for f in h.gcs.folders.values()}


def test_creates_the_foundation_folders(real: Harness) -> None:
    planned = real.plan()
    assert len(planned["manifest"]["changes"]) == 5
    assert not real.gcs.folders, "planning must create nothing"

    real.pipeline().apply(planned["manifest_sha256"], ["reviewer"])
    names = ["Networking", "Non-production", "Production", "Sandbox", "Security"]
    assert tree(real) == dict.fromkeys(names, ORGANIZATION)
    published = real.gcs.json(INTERFACE)["outputs"]["folder_ids"]
    assert {f"folders/{number}" for number in published.values()} == set(real.gcs.folders)
    assert not real.plan("2")["needs_apply"]


def test_add_and_rename_keep_existing_folders(real: Harness) -> None:
    real.deploy("1")
    before = real.gcs.json(INTERFACE)["outputs"]["folder_ids"]
    configure(
        real,
        {
            "display_names": {"production": "Live"},
            "additional_folders": {
                "payments": {"display_name": "Payments", "parent": "production"}
            },
        },
    )
    changes = real.deploy("2")["manifest"]["changes"]
    assert sorted(change["actions"] for change in changes) == [["create"], ["update"]]
    after = real.gcs.json(INTERFACE)["outputs"]["folder_ids"]
    assert before.items() <= after.items()
    assert tree(real)["Payments"] == f"folders/{after['production']}"
    assert "Live" in tree(real) and "Production" not in tree(real)


def test_removing_a_folder_from_configuration_is_blocked(real: Harness) -> None:
    configure(real, {"additional_folders": {"payments": {"display_name": "Payments"}}})
    real.deploy("1")
    state, folders = real.gcs.objects[STATE], dict(real.gcs.folders)
    configure(real, {})
    with pytest.raises((PipelineError, TerraformError), match=r"CRITICAL-DELETE|destroy"):
        real.plan("2")
    assert (real.gcs.objects[STATE], real.gcs.folders) == (state, folders)


def test_partial_failure_is_continued_by_a_new_run(real: Harness) -> None:
    """The offline half of DR-02."""
    planned = real.plan("1")
    real.gcs.refuse_folder = "Sandbox"
    with pytest.raises(TerraformError, match="sandbox"):
        real.pipeline("1").apply(planned["manifest_sha256"], ["reviewer"])
    assert real.record("1")["state"] == "FAILED"
    assert INTERFACE not in real.gcs.objects, "later stages must stay blocked"
    created = dict(real.gcs.folders)
    assert len(created) == 4

    real.gcs.refuse_folder = None
    changes = real.deploy("2")["manifest"]["changes"]
    assert [change["actions"] for change in changes] == [["create"]]
    assert created.items() <= real.gcs.folders.items()
    assert len(real.gcs.folders) == 5
