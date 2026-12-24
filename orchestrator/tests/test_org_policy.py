"""The real org-policy root, applied through the pipeline to a fake Organization Policy API."""

import shutil
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml
from harness import Harness, needs_tools

from foundationctl.loading import FRAMEWORK_ROOT, load_yaml
from foundationctl.pipeline import PipelineError
from foundationctl.terraform import TerraformError

pytestmark = needs_tools
ORGANIZATION = "organizations/123456789012"
# Set by Google on organizations created since May 2024.
PRESET = {
    "iam.managed.disableServiceAccountKeyCreation": {"rules": [{"enforce": True}]},
    "storage.uniformBucketLevelAccess": {"rules": [{"enforce": True}]},
    "iam.allowedPolicyMemberDomains": {"rules": [{"values": {"allowedValues": ["is:C09999999"]}}]},
}


@pytest.fixture
def org(real: Harness) -> Harness:
    real.publish("hierarchy", {"folder_ids": {}})
    return real


def spec(h: Harness, constraint: str, parent: str = ORGANIZATION) -> Any:
    return h.gcs.org_policies[f"{parent}/policies/{constraint}"]["spec"]


def exceptions(h: Harness, *items: dict[str, Any]) -> None:
    (h.repo / "exceptions.yaml").write_text(yaml.safe_dump({"exceptions": list(items)}))


CONTROLS = [
    control
    for control in load_yaml(FRAMEWORK_ROOT / "baselines" / "controls.yaml")["controls"].values()
    if "constraint" in control
]
WEB = "projects/example-site/zones/asia-south1-a/instances/web"


def lift(control: str, number: int = 1) -> dict[str, Any]:
    today = datetime.now(UTC).date()
    return {
        "id": f"EXC-000{number}",
        "control": control,
        "scope": "projects/example-site",
        "justification": "Public website assets",
        "owner": "web-team",
        "approved_by": "security-reviewer",
        "approval_reference": "PR-42",
        "approved_on": str(today - timedelta(days=1)),
        "expires_on": str(today + timedelta(days=30)),
    }


def test_enforces_the_baseline(org: Harness) -> None:
    org.deploy("1", "org-policy")
    assert len(org.gcs.org_policies) == len(CONTROLS)
    assert spec(org, "storage.publicAccessPrevention")["rules"] == [{"enforce": True}]
    assert spec(org, "compute.vmExternalIpAccess")["rules"] == [{"denyAll": True}]
    regions = spec(org, "gcp.resourceLocations")["rules"][0]["values"]["allowedValues"]
    assert sorted(regions) == ["in:asia-south1-locations", "in:asia-south2-locations"]
    assert not org.plan("2", "org-policy")["needs_apply"]


def test_new_organization_policies_are_adopted(org: Harness) -> None:
    for name, value in PRESET.items():
        full = f"{ORGANIZATION}/policies/{name}"
        org.gcs.org_policies[full] = {"name": full, "spec": value}
    planned = org.plan("1", "org-policy")
    with pytest.raises(TerraformError, match="409"):
        org.pipeline("1", "org-policy").apply(planned["manifest_sha256"], ["reviewer"])

    unrelated = "constraints/essentialcontacts.managed.allowedContactDomains"
    names = [f"constraints/{name}" for name in PRESET]
    org.configure("organization", {"existing_policies": [*names, unrelated]})
    org.deploy("2", "org-policy")
    domains = spec(org, "iam.allowedPolicyMemberDomains")["rules"][0]["values"]["allowedValues"]
    assert domains == ["is:C01234567"]
    assert not org.plan("3", "org-policy")["needs_apply"]


def test_exception_is_added_and_then_removed(org: Harness) -> None:
    exceptions(
        org,
        lift("storage.publicAccessPrevention"),
        lift("compute.vmExternalIpAccess", 2) | {"allowed_values": [WEB]},
    )
    org.deploy("1", "org-policy")
    site = "projects/example-site"
    assert spec(org, "storage.publicAccessPrevention", site)["rules"] == [{"enforce": False}]
    # Only the named machine may have a public address, not every machine in the project.
    assert spec(org, "compute.vmExternalIpAccess", site)["rules"] == [
        {"values": {"allowedValues": [WEB]}}
    ]
    assert spec(org, "storage.publicAccessPrevention")["rules"] == [{"enforce": True}]

    exceptions(org)
    changes = org.deploy("2", "org-policy")["manifest"]["changes"]
    assert [change["actions"] for change in changes] == [["delete"], ["delete"]]
    assert len(org.gcs.org_policies) == len(CONTROLS)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('? "TRUE" : null\n      deny_all', '? "FALSE" : null\n      deny_all'),
        (
            "for_each = var.policies\n",
            'for_each = { for k, v in var.policies : k => v if k != "sql.restrictPublicIp" }\n',
        ),
    ],
)
def test_changed_terraform_code_cannot_weaken_the_baseline(
    org: Harness, tmp_path: Path, old: str, new: str
) -> None:
    """The offline half of SEC-02: the policy check does not trust the Terraform code."""
    copy = tmp_path / "framework"
    for name in ("roots", "modules", "baselines"):
        shutil.copytree(
            FRAMEWORK_ROOT / name, copy / name, ignore=shutil.ignore_patterns(".terraform")
        )
    main = copy / "modules/organization-policies/main.tf"
    assert old in main.read_text()
    main.write_text(main.read_text().replace(old, new))
    pipeline = replace(org.pipeline("1", "org-policy"), roots=copy / "roots")
    with pytest.raises(PipelineError, match="ORG-POLICY"):
        pipeline.plan()
