"""The real network roots, applied through the pipeline to fake Compute and DNS APIs."""

import shutil
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml
from harness import Harness, needs_tools

from foundationctl.loading import FRAMEWORK_ROOT
from foundationctl.pipeline import PipelineError
from foundationctl.terraform import TerraformError

pytestmark = needs_tools
ROOT = "networking/prod"
HOST = "customer-a-netp-x1"
SHOP = {
    "display_name": "Web shop",
    "folder": "production",
    "environment": "prod",
    "application": "shop",
    "apis": ["compute.googleapis.com"],
    "subnets": ["app"],
}
RULE = {
    "description": "Office network to the web shop.",
    "direction": "ingress",
    "priority": 1000,
    "from": ["192.168.10.0/24"],
    "to": ["10.0.0.0/20"],
    "protocol": "tcp",
    "ports": ["443"],
}


@pytest.fixture
def cloud(real: Harness) -> Harness:
    keys = ("logs", "sec", "kms", "netp", "netn", "shop", "gkep")
    projects = {key: f"customer-a-{key}-x1" for key in keys}
    numbers = {key: str(700 + index) for index, key in enumerate(keys)}
    real.publish("hierarchy", {"folder_ids": {}})
    real.publish("org-policy", {"enforced_constraints": [], "exceptions": {}})
    real.publish("projects", {"project_ids": projects, "project_numbers": numbers})
    real.publish("iam", {"deployers": ["networking"]})
    real.publish("audit-kms", {"audit_bucket_id": "x", "audit_sink_id": "x", "key_ids": {}})
    return real


@pytest.fixture
def plain(cloud: Harness) -> Harness:
    """Without clusters, which need a subnet of their own."""
    cloud.configure("gke", {"enabled": False})
    return cloud


def environments(h: Harness, **changes: Any) -> dict[str, Any]:
    prod = {"cidrs": ["10.0.0.0/16"], "subnets": {"app": {"range": "10.0.0.0/20"}}, **changes}
    nonprod = {"cidrs": ["10.1.0.0/16"], "subnets": {"app": {"range": "10.1.0.0/20"}}}
    return {"environments": {"prod": prod, "nonprod": nonprod}}


def test_builds_a_closed_network_and_shares_it(cloud: Harness) -> None:
    cloud.configure("projects", {"additional": {"shop": SHOP}})
    cloud.deploy("1", ROOT)
    net = cloud.gcs.network
    assert set(net.named("subnetworks", HOST)) == {"app", "gke"}
    # GCP's own route is gone. The three that remain were put there on purpose.
    routes = {route["destRange"] for route in net.named("routes", HOST).values()}
    assert routes == {"199.36.153.8/30", "34.126.0.0/18", "0.0.0.0/0"}
    assert "default-route-1" not in net.named("routes", HOST)

    policy = net.named("firewallPolicies", HOST)["prod"]
    denied = {rule["direction"] for rule in policy["rules"].values() if rule["action"] == "deny"}
    assert denied == {"INGRESS", "EGRESS"}
    # The policy runs before classic rules, so it must allow the cluster's own traffic. Only
    # that may come in.
    allowed = [
        rule
        for rule in policy["rules"].values()
        if rule["action"] == "allow" and rule["direction"] == "INGRESS"
    ]
    assert {rule["priority"] for rule in allowed} == {60010, 60011}
    gke = net.named("subnetworks", HOST)["gke"]
    cluster = {gke["ipCidrRange"], *(r["ipCidrRange"] for r in gke["secondaryIpRanges"])}
    assert all(set(rule["match"]["destIpRanges"]) == cluster for rule in allowed)
    assert set(policy["associations"]) == {"prod"}

    # Nothing can use the network until its firewall is attached.
    order = [index for index, call in enumerate(net.log) if "addAssociation" in call]
    order += [index for index, call in enumerate(net.log) if "enableXpnHost" in call]
    assert order == sorted(order)
    assert len(order) == 2

    assert net.hosts == {"customer-a-shop-x1": HOST, "customer-a-gkep-x1": HOST}
    access = {path.split("/")[-1]: roles for path, roles in net.subnet_access.items()}
    member = "serviceAccount:705@cloudservices.gserviceaccount.com"
    clusters = {
        "serviceAccount:706@cloudservices.gserviceaccount.com",
        "serviceAccount:service-706@container-engine-robot.iam.gserviceaccount.com",
    }
    assert access == {
        "app": {"roles/compute.networkUser": {member}},
        "gke": {"roles/compute.networkUser": clusters},
    }
    assert not cloud.plan("2", ROOT)["needs_apply"]
    assert not net.named("networks", "customer-a-netn-x1"), "the other network is untouched"


NAT = 'module.network.module.nat.google_compute_router_nat.this["asia-south1"]'


def destructive(h: Harness, *addresses: str) -> None:
    today = datetime.now(UTC).date()
    item = {
        "id": "EXC-0001",
        "control": "foundation.destructiveChange",
        "scope": f"projects/{HOST}",
        "justification": "The customer no longer allows internet access.",
        "owner": "network-team",
        "approved_by": "security-reviewer",
        "approval_reference": "PR-7",
        "approved_on": str(today - timedelta(days=1)),
        "expires_on": str(today + timedelta(days=7)),
        "addresses": list(addresses),
    }
    (h.repo / "exceptions.yaml").write_text(yaml.safe_dump({"exceptions": [item]}))


def test_rules_and_nat_can_change(plain: Harness) -> None:
    plain.configure("network", environments(plain))
    plain.deploy("1", ROOT)
    network = environments(plain, firewall_rules={"office": RULE}) | {"nat_enabled": False}
    plain.configure("network", network)
    # Removing NAT cuts machines off, so it needs an approved exception for this resource.
    with pytest.raises(PipelineError, match="CRITICAL-DELETE"):
        plain.plan("2", ROOT)
    destructive(plain, NAT)
    plain.deploy("3", ROOT)
    net = plain.gcs.network
    rules = net.named("firewallPolicies", HOST)["prod"]["rules"]
    assert rules[1000]["match"]["srcIpRanges"] == ["192.168.10.0/24"]
    assert 60002 not in rules, "HTTPS to the internet must close together with NAT"
    routes = {route["destRange"] for route in net.named("routes", HOST).values()}
    assert "0.0.0.0/0" not in routes


def test_permanent_ranges_are_protected(plain: Harness) -> None:
    plain.configure("network", environments(plain))
    plain.deploy("1", ROOT)
    plain.configure("network", environments(plain, subnets={"app": {"range": "10.0.64.0/20"}}))
    with pytest.raises((PipelineError, TerraformError), match=r"CRITICAL-DELETE|destroy"):
        plain.plan("2", ROOT)
    plain.configure("network", environments(plain, subnets={"new": {"range": "10.0.64.0/20"}}))
    with pytest.raises((PipelineError, TerraformError), match=r"CRITICAL-DELETE|destroy"):
        plain.plan("3", ROOT)


def test_failure_never_leaves_an_open_network(cloud: Harness) -> None:
    """If the firewall cannot be attached, no project joins and nothing gets a way out."""
    planned = cloud.plan("1", ROOT)
    cloud.gcs.network.refuse = "addAssociation"
    with pytest.raises(TerraformError, match="firewall"):
        cloud.pipeline("1", ROOT).apply(planned["manifest_sha256"], ["reviewer"])
    assert not cloud.gcs.network.enabled_hosts
    assert not cloud.gcs.network.named("routers", HOST)
    cloud.gcs.network.refuse = None
    cloud.deploy("2", ROOT)


@pytest.mark.parametrize(
    ("file", "old", "new", "rule"),
    [
        ("networking/vpc/main.tf", "private_ip_google_access = true", "", "NET-SUBNET"),
        ("networking/dns/main.tf", '"private"\n', '"public"\n', "NET-DNS-PUBLIC"),
        ("networking/firewall/main.tf", '= "deny"', '= "allow"', "NET-OPEN-INGRESS"),
        (
            "networking/shared-vpc/main.tf",
            '"roles/compute.networkUser"',
            '"roles/compute.networkAdmin"',
            "NET-SHARING",
        ),
    ],
)
def test_changed_terraform_code_cannot_open_it(
    cloud: Harness, tmp_path: Path, file: str, old: str, new: str, rule: str
) -> None:
    cloud.configure("projects", {"additional": {"shop": SHOP}})
    copy = tmp_path / "framework"
    for name in ("roots", "modules", "baselines"):
        ignore = shutil.ignore_patterns(".terraform")
        shutil.copytree(FRAMEWORK_ROOT / name, copy / name, ignore=ignore)
    changed = copy / "modules" / file
    assert old in changed.read_text()
    changed.write_text(changed.read_text().replace(old, new))
    pipeline = replace(cloud.pipeline("1", ROOT), roots=copy / "roots")
    with pytest.raises(PipelineError, match=rule):
        pipeline.plan()
