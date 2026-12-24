"""The real security root, applied through the pipeline to fake security services."""

import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from harness import Harness, needs_tools

from foundationctl.loading import FRAMEWORK_ROOT
from foundationctl.pipeline import PipelineError
from foundationctl.terraform import TerraformError

pytestmark = needs_tools
SEC = "projects/customer-a-sec-x1"
TOPIC = f"{SEC}/topics/security-findings"
NOTICE = "organizations/123456789012/locations/global/notificationConfigs/security-findings"
SECRET = f"{SEC}/secrets/payment"
IMAGES = f"{SEC}/locations/asia-south1/repositories/apps"
SHOP = {
    "display_name": "Web shop",
    "folder": "production",
    "environment": "prod",
    "application": "shop",
}
APP, BUILD = ({"project": "shop", "account": name} for name in ("shop-app", "shop-build"))
APP_MEMBER = "serviceAccount:shop-app@customer-a-shop-x1.iam.gserviceaccount.com"
BUILD_MEMBER = "serviceAccount:shop-build@customer-a-shop-x1.iam.gserviceaccount.com"
NODES = "serviceAccount:gke-nodes@customer-a-gkep-x1.iam.gserviceaccount.com"
SETTINGS: dict[str, Any] = {
    "secrets": {"payment": {"readers": [APP]}},
    "image_repositories": {"apps": {"readers": [APP], "writers": [BUILD]}},
}


@pytest.fixture
def cloud(real: Harness) -> Harness:
    keys = ("logs", "sec", "kms", "netp", "netn", "shop", "gkep")
    projects = {key: f"customer-a-{key}-x1" for key in keys}
    real.publish("hierarchy", {"folder_ids": {}})
    real.publish("org-policy", {"enforced_constraints": [], "exceptions": {}})
    real.publish("projects", {"project_ids": projects, "project_numbers": {}})
    real.publish("iam", {"deployers": ["security"]})
    data = "projects/customer-a-kms-x1/locations/asia-south1/keyRings/foundation/cryptoKeys/data"
    key_ids = {"data": data}
    real.publish("audit-kms", {"audit_bucket_id": "x", "audit_sink_id": "x", "key_ids": key_ids})
    real.configure("projects", {"additional": {"shop": SHOP}})
    real.configure("access", {"groups": {"security_admins": "sec@example.com"}})
    real.configure("security", SETTINGS)
    return real


@pytest.fixture
def bare(cloud: Harness) -> Harness:
    """Without access grants, which the provider waits several seconds for."""
    cloud.configure("access", {"groups": {}})
    cloud.configure("gke", {"enabled": False})
    cloud.configure("security", {"secrets": {"payment": {}}, "image_repositories": {"apps": {}}})
    return cloud


def test_builds_and_shares_the_services(cloud: Harness) -> None:
    cloud.deploy("1", "security")
    fake = cloud.gcs.security
    assert set(fake.items) == {TOPIC, NOTICE, SECRET, IMAGES}
    assert fake.items[NOTICE]["pubsubTopic"] == TOPIC
    assert fake.items[TOPIC]["messageStoragePolicy"]["allowedPersistenceRegions"] == ["asia-south1"]
    assert fake.items[IMAGES]["dockerConfig"]["immutableTags"] is True
    assert fake.access[SECRET] == {
        "roles/secretmanager.secretAccessor": {APP_MEMBER},
        "roles/secretmanager.secretVersionAdder": {"group:sec@example.com"},
    }
    assert fake.access[IMAGES] == {
        "roles/artifactregistry.reader": {APP_MEMBER, NODES},
        "roles/artifactregistry.writer": {BUILD_MEMBER},
    }
    # Clusters refuse every image that is not from the customer's own repositories.
    images = cloud.gcs.gke.image_policies["customer-a-gkep-x1"]
    assert images["defaultAdmissionRule"]["evaluationMode"] == "ALWAYS_DENY"
    pattern = "asia-south1-docker.pkg.dev/customer-a-sec-x1/apps/**"
    assert images["admissionWhitelistPatterns"] == [{"namePattern": pattern}]
    outputs = cloud.gcs.json("customer-a-stat-x1-interfaces/security/interface.json")["outputs"]
    assert outputs["findings_topic_id"] == TOPIC
    assert outputs["protected_cluster_projects"] == ["customer-a-gkep-x1"]
    assert not cloud.plan("2", "security")["needs_apply"]


def test_access_can_be_withdrawn(cloud: Harness) -> None:
    cloud.deploy("1", "security")
    cloud.configure("security", {"secrets": {"payment": {"readers": []}}})
    changes = cloud.deploy("2", "security")["manifest"]["changes"]
    assert [change["actions"] for change in changes] == [["delete"]]
    assert not cloud.gcs.security.access[SECRET].get("roles/secretmanager.secretAccessor")


@pytest.mark.parametrize(
    "change", [{"secrets": {}}, {"image_repositories": {}}, {"scc_tier": "none"}]
)
def test_nothing_is_deleted(bare: Harness, change: dict[str, Any]) -> None:
    bare.deploy("1", "security")
    bare.configure("security", change)
    with pytest.raises((PipelineError, TerraformError), match=r"CRITICAL-DELETE|destroy"):
        bare.plan("2", "security")


def test_inactive_command_center_can_be_fixed_later(bare: Harness) -> None:
    planned = bare.plan("1", "security")
    bare.gcs.security.scc_active = False
    with pytest.raises(TerraformError, match="not active"):
        bare.pipeline("1", "security").apply(planned["manifest_sha256"], ["reviewer"])
    assert SECRET in bare.gcs.security.items, "the other services do not depend on it"
    bare.gcs.security.scc_active = True
    bare.deploy("2", "security")
    assert NOTICE in bare.gcs.security.items


@pytest.mark.parametrize(
    ("file", "old", "new", "rule"),
    [
        ("scc/main.tf", 'state = \\"ACTIVE\\" AND ', "", "FINDINGS"),
        ("scc/main.tf", "= var.regions", '= ["us-central1"]', "FINDINGS"),
        (
            "secret-manager/main.tf",
            "= var.location",
            '= "us-central1"',
            "SECRET-STORAGE",
        ),
        (
            "secret-manager/main.tf",
            ".secretVersionAdder",
            ".secretAccessor",
            "SERVICE-ACCESS",
        ),
        ("supply-chain/main.tf", '"ALWAYS_DENY"', '"ALWAYS_ALLOW"', "GKE-IMAGES"),
        ("supply-chain/main.tf", "sort(var.allowed_images)", '["docker.io/*"]', "GKE-IMAGES"),
        ("supply-chain/main.tf", "immutable_tags = true", "immutable_tags = false", "IMAGE-TAGS"),
        (
            "supply-chain/main.tf",
            ".${each.value.role}",
            ".repoAdmin",
            "SERVICE-ACCESS",
        ),
    ],
)
def test_changed_terraform_code_cannot_weaken_it(
    cloud: Harness, tmp_path: Path, file: str, old: str, new: str, rule: str
) -> None:
    copy = tmp_path / "framework"
    for name in ("roots", "modules", "baselines"):
        ignore = shutil.ignore_patterns(".terraform")
        shutil.copytree(FRAMEWORK_ROOT / name, copy / name, ignore=ignore)
    changed = copy / "modules" / "security" / file
    assert old in changed.read_text()
    changed.write_text(changed.read_text().replace(old, new))
    pipeline = replace(cloud.pipeline("1", "security"), roots=copy / "roots")
    with pytest.raises(PipelineError, match=rule):
        pipeline.plan()
