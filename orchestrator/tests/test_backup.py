"""The real backup root, applied through the pipeline to a fake Backup for GKE."""

import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from harness import Harness, needs_tools

from foundationctl.loading import FRAMEWORK_ROOT
from foundationctl.pipeline import PipelineError
from foundationctl.terraform import TerraformError

pytestmark = needs_tools
STORE = "projects/customer-a-bkup-x1/locations/asia-south2"
PLAN = f"{STORE}/backupPlans/prod"
SOURCE = "projects/customer-a-gkep-x1/locations/asia-south1"
KEY = "projects/customer-a-kms-x1/locations/asia-south2/keyRings/foundation/cryptoKeys/backup"


@pytest.fixture
def cloud(real: Harness) -> Harness:
    for root in ("hierarchy", "org-policy", "iam", "networking/prod", "networking/nonprod"):
        real.publish(root, {})
    real.publish("security", {})
    projects = {key: f"customer-a-{key}-x1" for key in ("kms", "gkep", "gken", "bkup")}
    numbers = {key: str(777000000000 + index) for index, key in enumerate(projects)}
    real.publish("projects", {"project_ids": projects, "project_numbers": numbers})
    real.gcs.backup.numbers = {projects[key]: number for key, number in numbers.items()}
    real.publish("audit-kms", {"key_ids": {"backup": KEY}})
    real.publish("gke/prod", {"cluster_id": f"{SOURCE}/clusters/prod"})
    return real


def test_backs_up_to_another_project_and_region(cloud: Harness) -> None:
    cloud.deploy("1", "backup")
    made = cloud.gcs.backup.resources
    channels = {f"{SOURCE}/backupChannels/foundation", f"{STORE}/restoreChannels/prod"}
    assert set(made) == {PLAN, *channels}
    plan = made[PLAN]
    assert plan["backupSchedule"]["rpoConfig"]["targetRpoMinutes"] == 1440
    assert plan["retentionPolicy"] == {"backupRetainDays": 30, "backupDeleteLockDays": 7}
    config = plan["backupConfig"]
    assert config["encryptionKey"] == {"gcpKmsEncryptionKey": KEY}
    assert config["allNamespaces"] is config["includeVolumeData"] is True
    assert config["includeSecrets"] is True
    interface = cloud.gcs.json("customer-a-stat-x1-interfaces/backup/interface.json")
    assert interface["outputs"] == {"backup_plan_ids": {"prod": PLAN}}
    # Google answers with project numbers. That must not look like a change.
    assert not cloud.plan("2", "backup")["needs_apply"]


def test_profile_and_retention_can_change(cloud: Harness) -> None:
    cloud.deploy("1", "backup")
    cloud.configure("backup", {"profile": "CRITICAL", "retention_days": 14, "delete_lock_days": 10})
    changes = cloud.deploy("2", "backup")["manifest"]["changes"]
    assert [change["actions"] for change in changes] == [["update"]]
    plan = cloud.gcs.backup.resources[PLAN]
    assert plan["backupSchedule"]["rpoConfig"]["targetRpoMinutes"] == 60
    # A CRITICAL profile locks retention, so nobody can shorten it later.
    assert plan["retentionPolicy"] == {
        "backupRetainDays": 14,
        "backupDeleteLockDays": 10,
        "locked": True,
    }


def test_second_cluster_gets_its_own_plan(cloud: Harness) -> None:
    cloud.deploy("1", "backup")
    cloud.configure("gke", {"environments": ["prod", "nonprod"]})
    other = "projects/customer-a-gken-x1/locations/asia-south1/clusters/nonprod"
    cloud.publish("gke/nonprod", {"cluster_id": other})
    changes = cloud.deploy("2", "backup")["manifest"]["changes"]
    assert [change["actions"] for change in changes] == [["create"]] * 3
    assert cloud.gcs.backup.resources[f"{STORE}/backupPlans/nonprod"]["cluster"] == other


def test_missing_key_access_can_be_fixed_later(cloud: Harness) -> None:
    planned = cloud.plan("1", "backup")
    cloud.gcs.backup.fail_plan = True
    with pytest.raises(TerraformError, match="key cannot be used"):
        cloud.pipeline("1", "backup").apply(planned["manifest_sha256"], ["reviewer"])
    cloud.gcs.backup.fail_plan = False
    cloud.deploy("2", "backup")
    assert PLAN in cloud.gcs.backup.resources


def test_removing_backups_is_blocked(cloud: Harness) -> None:
    """Moving a plan or dropping a cluster would abandon the backups it holds."""
    cloud.deploy("1", "backup")
    cloud.configure("gke", {"environments": ["nonprod"]})
    other = "projects/customer-a-gken-x1/locations/asia-south1/clusters/nonprod"
    cloud.publish("gke/nonprod", {"cluster_id": other})
    with pytest.raises((PipelineError, TerraformError), match=r"CRITICAL-DELETE|destroy"):
        cloud.plan("2", "backup")


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("include_secrets     = true", "include_secrets     = false"),
        ("= var.delete_lock_days", "= 0"),
        ('"projects/${var.cluster_project_number}"', '"projects/123456789"'),
    ],
)
def test_policy_blocks_changed_code(cloud: Harness, tmp_path: Path, old: str, new: str) -> None:
    for folder in ("modules", "roots"):
        ignore = shutil.ignore_patterns(".terraform")
        shutil.copytree(FRAMEWORK_ROOT / folder, tmp_path / "fw" / folder, ignore=ignore)
    changed = tmp_path / "fw" / "modules" / "backup-dr" / "gke" / "main.tf"
    source = changed.read_text()
    assert old in source
    changed.write_text(source.replace(old, new))
    pipeline = replace(cloud.pipeline("1", "backup"), roots=tmp_path / "fw" / "roots")
    with pytest.raises(PipelineError, match="BACKUP"):
        pipeline.plan()
