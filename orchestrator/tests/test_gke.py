"""The real gke roots, applied through the pipeline to a fake GKE."""

import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from harness import Harness, needs_tools

from foundationctl.loading import FRAMEWORK_ROOT
from foundationctl.pipeline import PipelineError
from foundationctl.terraform import TerraformError

pytestmark = needs_tools
ROOT = "gke/prod"
CLUSTER = "projects/customer-a-gkep-x1/locations/asia-south1/clusters/prod"
POOL = f"{CLUSTER}/nodePools/general"
KEY = "projects/customer-a-kms-x1/locations/asia-south1/keyRings/foundation/cryptoKeys/gke"
KEYS = ("logs", "sec", "kms", "netp", "netn", "gkep", "gken")
GENERAL = {"machine_type": "e2-standard-4", "min_nodes": 3, "max_nodes": 9}


@pytest.fixture
def cloud(real: Harness) -> Harness:
    projects = {key: f"customer-a-{key}-x1" for key in KEYS}
    numbers = {key: str(700 + index) for index, key in enumerate(KEYS)}
    real.publish("hierarchy", {"folder_ids": {}})
    real.publish("org-policy", {"enforced_constraints": [], "exceptions": {}})
    real.publish("projects", {"project_ids": projects, "project_numbers": numbers})
    real.publish("iam", {"deployers": ["gke"]})
    real.publish(
        "audit-kms", {"audit_bucket_id": "x", "audit_sink_id": "x", "key_ids": {"gke": KEY}}
    )
    for name, host in (("prod", "netp"), ("nonprod", "netn")):
        subnet = f"projects/customer-a-{host}-x1/regions/asia-south1/subnetworks/gke"
        network = f"projects/customer-a-{host}-x1/global/networks/{name}"
        real.publish(
            f"networking/{name}", {"network_id": network, "subnets": {"gke": {"id": subnet}}}
        )
    clusters = [projects["gkep"], projects["gken"]]
    real.publish("security", {"protected_cluster_projects": clusters})
    return real


def apply(h: Harness, run_id: str, root: str = ROOT) -> None:
    planned = h.plan(run_id, root)
    h.pipeline(run_id, root).apply(planned["manifest_sha256"], ["reviewer"])


def test_builds_a_private_cluster(cloud: Harness) -> None:
    cloud.deploy("1", ROOT)
    fake = cloud.gcs.gke
    assert set(fake.clusters) == {CLUSTER}
    # A pool's name gets a unique ending, so a replacement can start beside it.
    (name,) = fake.pools
    assert name.startswith(f"{POOL}-"), "the first pool must be gone"
    made = fake.clusters[CLUSTER]
    assert made["networkConfig"]["defaultEnablePrivateNodes"] is True
    assert made["databaseEncryption"] == {"state": "ENCRYPTED", "keyName": KEY}
    assert made["binaryAuthorization"]["evaluationMode"] == "PROJECT_SINGLETON_POLICY_ENFORCE"
    endpoint = made["controlPlaneEndpointsConfig"]["ipEndpointsConfig"]
    assert endpoint["enablePublicEndpoint"] is False
    allowed = endpoint["authorizedNetworksConfig"]
    assert [block["cidrBlock"] for block in allowed["cidrBlocks"]] == ["10.0.0.0/16"]
    assert allowed["gcpPublicCidrsAccessEnabled"] is False
    # Even the first pool, which lives for minutes, must not use the default account.
    account = "gke-nodes@customer-a-gkep-x1.iam.gserviceaccount.com"
    assert made["nodeConfig"]["serviceAccount"] == account
    pool = fake.pools[name]
    assert pool["config"]["serviceAccount"] == account
    assert pool["config"]["shieldedInstanceConfig"]["enableSecureBoot"] is True
    assert pool["autoscaling"]["totalMaxNodeCount"] == 9
    assert "initialClusterVersion" not in made, "the release channel chooses the version"
    outputs = cloud.gcs.json(f"customer-a-stat-x1-interfaces/{ROOT}/interface.json")["outputs"]
    assert outputs["cluster_id"] == CLUSTER
    assert not cloud.plan("2", ROOT)["needs_apply"]


def test_admin_access_can_move_to_the_dns_name(cloud: Harness) -> None:
    cloud.deploy("0", ROOT)
    cloud.configure("gke", {"admin_access": "dns"})
    changes = cloud.deploy("1", ROOT)["manifest"]["changes"]
    assert [change["actions"] for change in changes] == [["update"]]
    endpoints = cloud.gcs.gke.clusters[CLUSTER]["controlPlaneEndpointsConfig"]
    assert endpoints["dnsEndpointConfig"]["allowExternalTraffic"] is True
    assert endpoints["ipEndpointsConfig"]["enabled"] is False
    assert not cloud.plan("2", ROOT)["needs_apply"]


def test_settings_and_pools_can_change(cloud: Harness) -> None:
    cloud.deploy("1", ROOT)
    window = {"days": ["SU"], "start_time": "20:00", "hours": 5}
    pools = {"general": GENERAL, "memory": GENERAL | {"machine_type": "n2-highmem-4"}}
    changed = {"release_channel": "STABLE", "maintenance_window": window, "node_pools": pools}
    cloud.configure("gke", changed)
    changes = cloud.deploy("2", ROOT)["manifest"]["changes"]
    assert sorted(change["actions"] for change in changes) == [["create"], ["update"]]
    cluster = cloud.gcs.gke.clusters[CLUSTER]
    assert cluster["releaseChannel"]["channel"] == "STABLE"
    assert cluster["maintenancePolicy"]["window"]["recurringWindow"]["recurrence"].endswith("SU")

    cloud.configure("gke", {"node_pools": {"general": GENERAL}})
    changes = cloud.deploy("3", ROOT)["manifest"]["changes"]
    assert [change["actions"] for change in changes] == [["delete"]]
    (name,) = cloud.gcs.gke.pools
    assert name.startswith(f"{POOL}-")


def test_environments_are_separate(cloud: Harness) -> None:
    with pytest.raises(PipelineError, match="not a root this customer uses"):
        cloud.plan("1", "gke/nonprod")
    cloud.configure("gke", {"environments": ["nonprod"]})
    cloud.deploy("2", "gke/nonprod")
    (name,) = cloud.gcs.gke.clusters
    assert name == "projects/customer-a-gken-x1/locations/asia-south1/clusters/nonprod"
    assert "customer-a-netn-x1" in cloud.gcs.gke.clusters[name]["network"]


def test_needs_image_rules_first(cloud: Harness) -> None:
    """Clusters were switched on, but the security stage has not run since."""
    cloud.publish("security", {"protected_cluster_projects": []})
    with pytest.raises(TerraformError, match="Invalid value for variable"):
        cloud.plan("1", ROOT)


def test_failed_cluster_is_never_replaced(cloud: Harness) -> None:
    """An administrator deletes a broken cluster. The pipeline must not decide that."""
    planned = cloud.plan("1", ROOT)
    cloud.gcs.gke.fail_creation = True
    with pytest.raises(TerraformError, match=r"error state"):
        cloud.pipeline("1", ROOT).apply(planned["manifest_sha256"], ["reviewer"])
    cloud.gcs.gke.fail_creation = False
    with pytest.raises((PipelineError, TerraformError), match=r"CRITICAL-DELETE|destroy"):
        cloud.plan("2", ROOT)
    assert set(cloud.gcs.gke.clusters) == {CLUSTER}
    cloud.gcs.gke.clusters.clear()
    cloud.gcs.gke.pools.clear()
    cloud.deploy("3", ROOT)


def test_removing_a_cluster_is_blocked(cloud: Harness) -> None:
    cloud.deploy("1", ROOT)
    subnet = {"gke": {"id": "projects/customer-a-netp-x1/regions/asia-south1/subnetworks/other"}}
    network = "projects/customer-a-netp-x1/global/networks/prod"
    cloud.publish("networking/prod", {"network_id": network, "subnets": subnet})
    with pytest.raises((PipelineError, TerraformError), match=r"CRITICAL-DELETE|destroy"):
        cloud.plan("2", ROOT)


@pytest.mark.parametrize(
    ("module", "old", "new", "rule"),
    [
        ("cluster", "enable_private_endpoint = true", "enable_private_endpoint = false", "PUBLIC"),
        ("cluster", '"PROJECT_SINGLETON_POLICY_ENFORCE"', '"DISABLED"', "GKE-CLUSTER"),
        ("cluster", "for_each = var.admin_ranges", 'for_each = ["10.0.0.0/8"]', "GKE-CLUSTER"),
        ("node-pool", "= var.service_account", '= "default"', "GKE-NODES"),
        ("node-pool", "= var.max_nodes", "= 500", "GKE-NODES"),
    ],
)
def test_policy_blocks_changed_code(
    cloud: Harness, tmp_path: Path, module: str, old: str, new: str, rule: str
) -> None:
    for folder in ("modules", "roots"):
        ignore = shutil.ignore_patterns(".terraform")
        shutil.copytree(FRAMEWORK_ROOT / folder, tmp_path / "fw" / folder, ignore=ignore)
    changed = tmp_path / "fw" / "modules" / "gke" / module / "main.tf"
    source = changed.read_text()
    assert old in source
    changed.write_text(source.replace(old, new))
    pipeline = replace(cloud.pipeline("1", ROOT), roots=tmp_path / "fw" / "roots")
    with pytest.raises(PipelineError, match=rule):
        pipeline.plan()
