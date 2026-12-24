"""The real IAM root, applied through the pipeline to a fake that limits grants like bootstrap."""

import re
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from harness import Harness, needs_tools

from foundationctl.loading import FRAMEWORK_ROOT, load_yaml
from foundationctl.pipeline import PipelineError
from foundationctl.terraform import TerraformError

ROLES = load_yaml(FRAMEWORK_ROOT / "baselines" / "grantable_roles.yaml")["grantable_roles"]
KEYS = ("security", "networking", "production", "nonproduction", "sandbox")
NETWORKING, LOGS = "folders/500000000001", "projects/customer-a-logs-x1"
DEPLOYER = "serviceAccount:tf-apply-networking@customer-a-iden-x1.iam.gserviceaccount.com"
OWNER = "user:administrator@example.com"
# Each of these can change access to a project or folder, or act as another identity.
SCOPES = [scope for scope in ROLES if scope != "people"]
FORBIDDEN = {
    "roles/owner",
    "roles/editor",
    "roles/resourcemanager.organizationAdmin",
    "roles/resourcemanager.folderAdmin",
    "roles/resourcemanager.folderIamAdmin",
    "roles/resourcemanager.projectIamAdmin",
    "roles/iam.denyAdmin",
    "roles/iam.organizationRoleAdmin",
    "roles/iam.roleAdmin",
    "roles/iam.securityAdmin",
    "roles/iam.serviceAccountAdmin",
    "roles/iam.serviceAccountKeyAdmin",
    "roles/iam.serviceAccountTokenCreator",
    "roles/iam.serviceAccountUser",
    "roles/iam.workloadIdentityPoolAdmin",
    "roles/iam.workloadIdentityUser",
}


def test_approved_roles() -> None:
    for scope in SCOPES:
        assert len(set(ROLES[scope])) == len(ROLES[scope]) <= 10, "GCP accepts 10 per condition"
        # A cluster cannot be built without this one. Policies and deny rules limit its use.
        accepted = {"roles/iam.serviceAccountUser"} if scope == "cluster_project" else set()
        assert FORBIDDEN & set(ROLES[scope]) == accepted
    assert set(ROLES["people"]) <= {role for scope in SCOPES for role in ROLES[scope]}


def test_backup_deployer_cannot_delete_or_restore() -> None:
    source = (FRAMEWORK_ROOT / "bootstrap" / "main.tf").read_text()
    role = source.split('_iam_custom_role" "backup"')[1].split("resource ")[0]
    assert '"gkebackup.backupPlans.create"' in role
    assert not re.search(r'"gkebackup[^"]*(delete|IamPolicy|restores|restorePlans|backups)', role)


def test_only_the_gke_deployer_can_use_service_accounts() -> None:
    source = (FRAMEWORK_ROOT / "bootstrap" / "main.tf").read_text()
    rule = source.split('description = "Only the gke deployer may run something')[1]
    assert 'if name != "tf-apply-gke"' in rule
    assert 'denied_permissions = ["iam.googleapis.com/serviceAccounts.actAs"]' in rule


@pytest.fixture
def access(real: Harness) -> Harness:
    folders = {key: str(500000000000 + index) for index, key in enumerate(KEYS)}
    keys = ("logs", "sec", "fin", "kms", "netp", "netn", "gkep", "bkup")
    projects = {key: f"customer-a-{key}-x1" for key in keys}
    real.publish("hierarchy", {"folder_ids": folders})
    real.publish("org-policy", {"enforced_constraints": [], "exceptions": {}})
    real.publish(
        "projects", {"project_ids": projects, "project_numbers": {"gkep": "42", "bkup": "77"}}
    )
    real.gcs.grantable = ROLES
    # Access that someone else manages. It must survive every run.
    real.gcs.iam = {name: {"roles/owner": {OWNER}} for name in (NETWORKING, LOGS)}
    return real


@needs_tools
def test_grants_and_removes_access(access: Harness) -> None:
    groups = {"auditors": "auditors@example.com", "network_admins": "net@example.com"}
    access.configure("access", {"groups": groups})
    access.deploy("1", "iam")
    iam = access.gcs.iam
    assert iam[NETWORKING]["roles/compute.networkAdmin"] == {DEPLOYER}
    assert "group:net@example.com" in iam[NETWORKING]["roles/compute.viewer"]
    writer = "serviceAccount:service-org-123456789012@gcp-sa-logging.iam.gserviceaccount.com"
    assert iam[LOGS]["roles/logging.bucketWriter"] == {writer}
    assert iam[LOGS]["roles/logging.privateLogViewer"] == {"group:auditors@example.com"}
    assert any(len(changed) > 1 for _, changed in access.gcs.iam_writes), "requests are combined"
    agent = "serviceAccount:service-42@container-engine-robot.iam.gserviceaccount.com"
    assert iam["projects/customer-a-netp-x1"] == {"roles/container.hostServiceAgentUser": {agent}}
    builder = "serviceAccount:tf-apply-gke@customer-a-iden-x1.iam.gserviceaccount.com"
    cluster = iam["projects/customer-a-gkep-x1"]
    assert cluster["roles/iam.serviceAccountUser"] == {builder}
    assert builder not in cluster["roles/binaryauthorization.policyEditor"]
    backups = "serviceAccount:service-77@gcp-sa-gkebackup.iam.gserviceaccount.com"
    assert cluster["roles/gkebackup.serviceAgent"] == {backups}
    store = iam["projects/customer-a-bkup-x1"]
    assert store["roles/gkebackup.crossProjectServiceAgent"] == {agent}
    assert not access.plan("2", "iam")["needs_apply"]

    access.configure("access", {"groups": {"auditors": "auditors@example.com"}})
    changes = access.deploy("3", "iam")["manifest"]["changes"]
    assert [change["actions"] for change in changes] == [["delete"]]
    assert "group:net@example.com" not in iam_members(access)
    for name in (NETWORKING, LOGS):
        assert access.gcs.iam[name]["roles/owner"] == {OWNER}


def iam_members(h: Harness) -> set[str]:
    return {m for policy in h.gcs.iam.values() for members in policy.values() for m in members}


@needs_tools
def test_every_approved_role_is_used(access: Harness) -> None:
    names = ("auditors", "network_admins", "observability_admins", "platform_engineers")
    more = ("security_admins", "cost_viewers", "cluster_admins", "recovery_admins")
    groups = {name: f"{name}@example.com" for name in (*names, *more)}
    access.configure("access", {"groups": groups})
    access.plan("1", "iam")
    source = (FRAMEWORK_ROOT / "roots" / "iam" / "main.tf").read_text()
    for role in {role for scope in SCOPES for role in ROLES[scope]}:
        assert f'"{role}"' in source, f"{role} is approved but never granted"


@needs_tools
@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('"roles/dns.admin"]', '"roles/resourcemanager.folderAdmin"]'),
        ('function = "networking"', 'function = "iam"'),
        ('function = "gke"', 'function = "security"'),
    ],
)
def test_changed_terraform_code_cannot_grant_more(
    access: Harness, tmp_path: Path, old: str, new: str
) -> None:
    copy = tmp_path / "framework"
    for name in ("roots", "modules", "baselines"):
        ignore = shutil.ignore_patterns(".terraform")
        shutil.copytree(FRAMEWORK_ROOT / name, copy / name, ignore=ignore)
    main = copy / "roots/iam/main.tf"
    assert old in main.read_text()
    main.write_text(main.read_text().replace(old, new))
    pipeline = replace(access.pipeline("1", "iam"), roots=copy / "roots")
    with pytest.raises(PipelineError, match="IAM-GRANT"):
        pipeline.plan()


@needs_tools
def test_role_missing_from_bootstrap_is_refused(access: Harness) -> None:
    """The list grew, but the administrator has not applied bootstrap again."""
    planned = access.plan("1", "iam")
    access.gcs.grantable = {**ROLES, "logs_project": []}
    with pytest.raises(TerraformError, match=r"logging\.configWriter"):
        access.pipeline("1", "iam").apply(planned["manifest_sha256"], ["reviewer"])
    # Read-only roles are also on the list for every project, so they still work.
    everywhere = {"roles/iam.securityReviewer", "roles/logging.viewer", "roles/monitoring.viewer"}
    assert set(access.gcs.iam[LOGS]) == {"roles/owner", *everywhere}
