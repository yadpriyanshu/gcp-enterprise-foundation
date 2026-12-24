"""The real finops root, applied through the pipeline to fake budgets and BigQuery."""

import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from harness import Harness, needs_tools

from foundationctl.loading import FRAMEWORK_ROOT
from foundationctl.pipeline import PipelineError
from foundationctl.terraform import TerraformError

pytestmark = needs_tools
FIN = "customer-a-fin-x1"
DATASET = f"projects/{FIN}/datasets/billing_export"
EXPORTER = {"role": "OWNER", "userByEmail": "billing-export-bigquery@system.gserviceaccount.com"}


@pytest.fixture
def cloud(real: Harness) -> Harness:
    real.publish("hierarchy", {"folder_ids": {}})
    real.publish("org-policy", {"enforced_constraints": [], "exceptions": {}})
    real.publish("projects", {"project_ids": {"fin": FIN}, "project_numbers": {}})
    real.publish("iam", {"deployers": ["finops"]})
    return real


def test_budget_and_cost_data(cloud: Harness) -> None:
    cloud.deploy("1", "finops")
    fake = cloud.gcs.costs
    ((name, budget),) = fake.budgets.items()
    assert name.startswith("billingAccounts/AAAAAA-BBBBBB-CCCCCC/budgets/")
    assert budget["amount"] == {"specifiedAmount": {"currencyCode": "INR", "units": "3000"}}
    assert budget["budgetFilter"]["resourceAncestors"] == ["organizations/123456789012"]
    rules = [(rule["thresholdPercent"], rule["spendBasis"]) for rule in budget["thresholdRules"]]
    current = [(share, "CURRENT_SPEND") for share in (0.5, 0.8, 1)]
    assert rules == [*current, (1, "FORECASTED_SPEND")]
    assert set(fake.datasets) == {DATASET}
    assert fake.datasets[DATASET]["location"] == "asia-south1"
    assert not cloud.plan("2", "finops")["needs_apply"]


def test_the_export_account_keeps_its_access(cloud: Harness) -> None:
    """Google adds this account when a person switches the export on. Removing it loses data."""
    cloud.deploy("1", "finops")
    dataset = cloud.gcs.costs.datasets[DATASET]
    dataset["access"] = [*dataset["access"], EXPORTER]
    assert not cloud.plan("2", "finops")["needs_apply"]
    cloud.configure("projects", {"owner": "new-team"})
    cloud.deploy("3", "finops")
    dataset = cloud.gcs.costs.datasets[DATASET]
    assert dataset["labels"]["owner"] == "new-team"
    assert EXPORTER in dataset["access"]


def test_extra_addresses_come_and_go(cloud: Harness) -> None:
    cloud.configure("finops", {"alert_emails": ["finance@example.com"]})
    cloud.deploy("1", "finops")
    channels = cloud.gcs.monitoring.of("notificationChannels")
    (budget,) = cloud.gcs.costs.budgets.values()
    told = budget["notificationsRule"]
    assert told["monitoringNotificationChannels"] == [channels["finance@example.com"]["name"]]
    assert not told.get("disableDefaultIamRecipients")

    cloud.configure("finops", {"alert_emails": [], "budget_amount": 5000})
    cloud.deploy("2", "finops")
    (budget,) = cloud.gcs.costs.budgets.values()
    assert budget["amount"]["specifiedAmount"]["units"] == "5000"
    assert "notificationsRule" not in budget
    assert not cloud.gcs.monitoring.of("notificationChannels")
    assert not cloud.plan("3", "finops")["needs_apply"]


@pytest.mark.parametrize("problem", ["currency", "access"])
def test_run_again_after_a_billing_problem(cloud: Harness, problem: str) -> None:
    planned = cloud.plan("1", "finops")
    fake = cloud.gcs.costs
    fake.currency = "USD" if problem == "currency" else "INR"
    fake.can_manage_budgets = problem != "access"
    message = "currency differs" if problem == "currency" else "permission"
    with pytest.raises(TerraformError, match=message):
        cloud.pipeline("1", "finops").apply(planned["manifest_sha256"], ["reviewer"])
    fake.currency, fake.can_manage_budgets = "INR", True
    cloud.deploy("2", "finops")
    assert len(fake.budgets) == len(fake.datasets) == 1


@pytest.mark.parametrize(
    ("section", "change"),
    [
        ("finops", {"export_location": "asia-southeast1"}),
        ("organization", {"billing_account_id": "DDDDDD-EEEEEE-FFFFFF"}),
    ],
)
def test_nothing_is_replaced(cloud: Harness, section: str, change: dict[str, str]) -> None:
    cloud.deploy("1", "finops")
    regions = ["asia-south1", "asia-south2", "asia-southeast1"]
    cloud.configure("regions", {"allowed": regions})
    cloud.configure(section, change)
    with pytest.raises((PipelineError, TerraformError), match=r"CRITICAL-DELETE|destroy"):
        cloud.plan("2", "finops")


@pytest.mark.parametrize(
    ("file", "old", "new", "rule"),
    [
        ("budgets", "= tostring(var.amount)", '= "999999"', "COSTS"),
        ("budgets", "for_each = var.thresholds", "for_each = [2]", "COSTS"),
        ("budgets", '["organizations/${var.organization_id}"]', '["folders/1"]', "COSTS"),
        (
            "billing-export",
            "delete_contents_on_destroy = false",
            "delete_contents_on_destroy = true",
            "DELETION-PROTECTION",
        ),
        (
            "billing-export",
            "  lifecycle {",
            '  access {\n    role = "READER"\n    special_group = "allAuthenticatedUsers"\n  }\n'
            "  lifecycle {",
            "COSTS",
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
    changed = copy / "modules/finops" / file / "main.tf"
    assert old in changed.read_text()
    changed.write_text(changed.read_text().replace(old, new))
    pipeline = replace(cloud.pipeline("1", "finops"), roots=copy / "roots")
    with pytest.raises(PipelineError, match=rf"\[{rule}\]"):
        pipeline.plan()
