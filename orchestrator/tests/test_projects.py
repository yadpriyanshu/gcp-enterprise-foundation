"""The real projects root, applied through the pipeline to fake project and billing APIs."""

from typing import Any

import pytest
from harness import Harness, needs_tools

from foundationctl.pipeline import PipelineError
from foundationctl.terraform import TerraformError
from foundationctl.validation import RESERVED_PROJECTS

pytestmark = needs_tools
BILLING = "billingAccounts/AAAAAA-BBBBBB-CCCCCC"
KEYS = ("security", "networking", "production", "nonproduction", "sandbox")
SHOP = {
    "display_name": "Web shop",
    "folder": "production",
    "environment": "prod",
    "application": "shop",
    "apis": ["run.googleapis.com"],
}


@pytest.fixture
def cloud(real: Harness) -> Harness:
    ids = {key: str(500000000000 + index) for index, key in enumerate(KEYS)}
    real.gcs.folders = {f"folders/{number}": {} for number in ids.values()}
    real.publish("hierarchy", {"folder_ids": ids})
    real.publish("org-policy", {"enforced_constraints": [], "exceptions": {}})
    return real


def published(h: Harness) -> Any:
    return h.gcs.json("customer-a-stat-x1-interfaces/projects/interface.json")["outputs"]


def test_creates_projects_and_plans_later_changes(cloud: Harness) -> None:
    cloud.deploy("1", "projects")
    first = published(cloud)["project_ids"]
    # Two reserved keys belong to bootstrap, and one to a cluster that is not configured.
    assert set(first) == RESERVED_PROJECTS - {"stat", "iden", "gken"}
    assert set(cloud.gcs.projects) == set(first.values())
    assert set(cloud.gcs.billing.items()) == {(name, BILLING) for name in first.values()}
    assert len(cloud.gcs.liens) == 8
    account = "gke-nodes@customer-a-gkep-x1.iam.gserviceaccount.com"
    assert [item["email"] for item in cloud.gcs.gke.accounts.values()] == [account]
    number = {key: cloud.gcs.projects[f"customer-a-{key}-x1"]["projectNumber"] for key in first}
    producers = f"projects/{number['bkup']}/locations/global/serviceProducers"
    secrets = f"projects/{number['sec']}/locations/global/serviceProducers"
    assert sorted(cloud.gcs.backup.accounts) == sorted(
        [f"{producers}/gkebackup.googleapis.com", f"{secrets}/secretmanager.googleapis.com"]
    )
    # Bootstrap limits each deployer's grants by these tags, so every project needs its own.
    tags = {b["parent"].rsplit("/", 1)[1]: b["tagValue"] for b in cloud.gcs.tag_bindings}
    roles = {v["name"]: v["shortName"] for v in cloud.gcs.tag_values.values()}
    assert {key: roles[tags[number[key]]] for key in ("kms", "logs", "bkup", "gkep")} == {
        "kms": "kms",
        "logs": "logs",
        "bkup": "backup",
        "gkep": "cluster",
    }
    assert "container.googleapis.com" in cloud.gcs.services["customer-a-netp-x1"]
    assert "container.googleapis.com" not in cloud.gcs.services["customer-a-netn-x1"]
    assert "cloudkms.googleapis.com" in cloud.gcs.services["customer-a-kms-x1"]
    kms = cloud.gcs.projects["customer-a-kms-x1"]
    assert kms["parent"] == {"id": "500000000000", "type": "folder"}
    assert kms["labels"]["customer_id"] == "customer-a"

    cloud.configure("projects", {"additional": {"shop": SHOP}, "owner": "new-team"})
    changes = cloud.plan("2", "projects")["manifest"]["changes"]
    updated = [change for change in changes if change["actions"] == ["update"]]
    assert len(updated) == 8, "a new owner label must update projects in place"
    assert all(change["actions"] in (["create"], ["update"]) for change in changes)
    added = [change["address"] for change in changes if change["actions"] == ["create"]]
    assert len(added) == 2, "one project and its API"

    # Another ID would mean another project, so it must never be accepted.
    cloud.configure("projects", {"id_suffix": "x2"})
    with pytest.raises((PipelineError, TerraformError), match=r"CRITICAL-DELETE|destroy"):
        cloud.plan("3", "projects")


def test_missing_billing_access_creates_nothing(cloud: Harness) -> None:
    planned = cloud.plan("1", "projects")
    cloud.gcs.can_use_billing = False
    with pytest.raises(TerraformError, match="billing"):
        cloud.pipeline("1", "projects").apply(planned["manifest_sha256"], ["reviewer"])
    assert not cloud.gcs.projects
    assert cloud.plan("2", "projects")["needs_apply"], "a new run must be able to continue"


def test_failed_billing_link_is_never_replaced(cloud: Harness) -> None:
    """Terraform then wants to replace the project, which would lose its permanent ID."""
    planned = cloud.plan("1", "projects")
    cloud.gcs.fail_billing_link = True
    with pytest.raises(TerraformError, match="billing"):
        cloud.pipeline("1", "projects").apply(planned["manifest_sha256"], ["reviewer"])
    assert len(cloud.gcs.projects) == 8
    assert not cloud.gcs.liens

    cloud.gcs.fail_billing_link = False
    with pytest.raises((PipelineError, TerraformError), match=r"CRITICAL-DELETE|destroy"):
        cloud.plan("2", "projects")
