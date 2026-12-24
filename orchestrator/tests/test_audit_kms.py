"""The real audit-kms root, applied through the pipeline to fake logging and key APIs."""

import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from harness import Harness, needs_tools

from foundationctl.loading import FRAMEWORK_ROOT
from foundationctl.pipeline import PipelineError
from foundationctl.terraform import TerraformError

pytestmark = needs_tools
BUCKET = "projects/customer-a-logs-x1/locations/asia-south1/buckets/audit"
SINK = "organizations/123456789012/sinks/audit"
RING = "projects/customer-a-kms-x1/locations/asia-south1/keyRings/foundation"


@pytest.fixture
def cloud(real: Harness) -> Harness:
    projects = {
        key: f"customer-a-{key}-x1" for key in ("logs", "sec", "kms", "netp", "gkep", "bkup")
    }
    real.publish("hierarchy", {"folder_ids": {}})
    real.publish("org-policy", {"enforced_constraints": [], "exceptions": {}})
    numbers = {"gkep": "42", "bkup": "77", "sec": "88"}
    real.publish("projects", {"project_ids": projects, "project_numbers": numbers})
    real.publish("iam", {"deployers": ["security"]})
    return real


def test_collects_audit_logs_and_creates_keys(cloud: Harness) -> None:
    cloud.deploy("1", "audit-kms")
    logs = cloud.gcs.log_resources
    assert set(logs) == {BUCKET, SINK}
    assert logs[BUCKET]["retentionDays"] == 400
    # Locked unless customer.yaml says otherwise, and open to queries.
    assert logs[BUCKET]["locked"] is True
    assert logs[BUCKET]["analyticsEnabled"] is True
    assert logs[SINK]["includeChildren"] is True
    assert logs[SINK]["destination"] == f"logging.googleapis.com/{BUCKET}"

    names = {name: f"{RING}/cryptoKeys/{name}" for name in ("backup", "data", "gke")}
    # Backups are encrypted where they are kept, so that losing one region loses neither.
    away = RING.replace("asia-south1", "asia-south2")
    unused, names["backup"] = names["backup"], f"{away}/cryptoKeys/backup"
    assert set(cloud.gcs.keys) == {RING, away, unused, *names.values()}
    assert cloud.gcs.keys[names["data"]]["rotationPeriod"] == "7776000s"
    agent = "serviceAccount:service-42@container-engine-robot.iam.gserviceaccount.com"
    role = "roles/cloudkms.cryptoKeyEncrypterDecrypter"
    volumes = "serviceAccount:service-77@gcp-sa-gkebackup.iam.gserviceaccount.com"
    both = {role: {agent, volumes}}
    secrets = "serviceAccount:service-88@gcp-sa-secretmanager.iam.gserviceaccount.com"
    assert cloud.gcs.key_access == {
        names["gke"]: {role: {agent}},
        names["backup"]: both,
        unused: both,
        names["data"]: {role: {secrets}},
    }
    interface = cloud.gcs.json("customer-a-stat-x1-interfaces/audit-kms/interface.json")
    assert interface["outputs"]["key_ids"] == names
    assert interface["outputs"]["audit_bucket_id"] == BUCKET
    assert not cloud.plan("2", "audit-kms")["needs_apply"]


def test_retention_can_grow_and_be_locked(cloud: Harness) -> None:
    # A test organization may leave it open, and lock it later.
    cloud.configure("audit_logs", {"lock_retention": False})
    cloud.deploy("1", "audit-kms")
    cloud.configure("audit_logs", {"retention_days": 730, "lock_retention": True})
    changes = cloud.deploy("2", "audit-kms")["manifest"]["changes"]
    assert [change["actions"] for change in changes] == [["update"]]
    bucket = cloud.gcs.log_resources[BUCKET]
    assert (bucket["retentionDays"], bucket["locked"]) == (730, True)


def test_another_log_writer_stops_the_stage(cloud: Harness) -> None:
    """The bucket would refuse its logs, so the stage must not report success."""
    planned = cloud.plan("1", "audit-kms")
    cloud.gcs.log_writer = "o123456789012-000001@gcp-sa-logging.iam.gserviceaccount.com"
    with pytest.raises(TerraformError, match="postcondition"):
        cloud.pipeline("1", "audit-kms").apply(planned["manifest_sha256"], ["reviewer"])
    key = "customer-a-stat-x1-interfaces/audit-kms/interface.json"
    assert key not in cloud.gcs.objects


def test_moving_region_is_blocked(cloud: Harness) -> None:
    """It would replace the log bucket and the keys, and lose what they protect."""
    cloud.deploy("1", "audit-kms")
    cloud.configure("regions", {"primary": "asia-south2"})
    cloud.configure("gke", {"enabled": False})
    cloud.configure("finops", {"export_location": "asia-south1"})
    cloud.configure("backup", {"location": "asia-south1"})
    with pytest.raises((PipelineError, TerraformError), match=r"CRITICAL-DELETE|destroy"):
        cloud.plan("2", "audit-kms")


def test_asking_for_another_region_keeps_existing_backups_readable(cloud: Harness) -> None:
    """The backup stage then refuses to move the plan, so its old key must keep working."""
    cloud.configure("backup", {"cross_region": False, "location": "asia-south1"})
    cloud.deploy("1", "audit-kms")
    before = cloud.gcs.key_access[f"{RING}/cryptoKeys/backup"]
    assert before
    cloud.configure("backup", {"cross_region": True, "location": "asia-south2"})
    changes = cloud.deploy("2", "audit-kms")["manifest"]["changes"]
    assert {action for change in changes for action in change["actions"]} == {"create"}
    assert cloud.gcs.key_access[f"{RING}/cryptoKeys/backup"] == before


@pytest.mark.parametrize(
    ("file", "old", "new", "rule"),
    [
        ("roots/audit-kms/main.tf", "cloudaudit.googleapis.com%2F", "nothing", "AUDIT-LOG"),
        (
            "modules/observability/log-sinks/main.tf",
            "projects/${var.project_id}/",
            "projects/somewhere-else/",
            "AUDIT-LOG",
        ),
        ("modules/security/kms/main.tf", '"2592000s"', '"86400s"', "KEY-DESTRUCTION"),
    ],
)
def test_changed_terraform_code_cannot_weaken_it(
    cloud: Harness, tmp_path: Path, file: str, old: str, new: str, rule: str
) -> None:
    copy = tmp_path / "framework"
    for name in ("roots", "modules", "baselines"):
        ignore = shutil.ignore_patterns(".terraform")
        shutil.copytree(FRAMEWORK_ROOT / name, copy / name, ignore=ignore)
    changed = copy / file
    assert old in changed.read_text()
    changed.write_text(changed.read_text().replace(old, new))
    pipeline = replace(cloud.pipeline("1", "audit-kms"), roots=copy / "roots")
    with pytest.raises(PipelineError, match=rule):
        pipeline.plan()
