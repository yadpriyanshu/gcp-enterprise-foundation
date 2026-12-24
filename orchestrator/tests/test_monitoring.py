"""The real monitoring root, applied through the pipeline to a fake Cloud Monitoring."""

import re
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from harness import Harness, needs_tools

from foundationctl.loading import FRAMEWORK_ROOT, load_yaml
from foundationctl.pipeline import PipelineError
from foundationctl.terraform import TerraformError

LOGS = "customer-a-logs-x1"
BUCKET = f"projects/{LOGS}/locations/asia-south1/buckets/audit"
BASELINE = load_yaml(FRAMEWORK_ROOT / "baselines" / "alerts.yaml")["alerts"]


# Event names as Google's audit logging pages list them.
EVENTS = {
    "access-changed": [
        "cloudresourcemanager.v3.organizations.setIamPolicy",
        "SetIamPolicy",
        "google.iam.v2.Policies.DeletePolicy",
        "google.iam.v3.PolicyBindings.UpdatePolicyBinding",
        "google.iam.v3.PrincipalAccessBoundaryPolicies.DeletePrincipalAccessBoundaryPolicy",
    ],
    "audit-logging-changed": [
        "google.logging.v2.ConfigServiceV2.UpdateSink",
        "google.logging.v2.ConfigServiceV2.CreateExclusion",
        "google.logging.v2.ConfigServiceV2.UpdateBucketAsync",
        "google.logging.v2.MetricsServiceV2.UpdateLogMetric",
        "google.monitoring.v3.AlertPolicyService.DeleteAlertPolicy",
        "google.monitoring.v3.SnoozeService.CreateSnooze",
    ],
    "credentials-changed": [
        "google.iam.v1.WorkloadIdentityPools.UpdateWorkloadIdentityPoolProvider",
        "google.iam.admin.v1.CreateServiceAccountKey",
        "google.iam.admin.v1.SetIAMPolicy",
        "storage.setIamPermissions",
    ],
    "guardrails-changed": [
        "google.cloud.orgpolicy.v2.OrgPolicy.UpdatePolicy",
        "google.cloud.orgpolicy.v2.OrgPolicy.DeleteCustomConstraint",
        "cloudresourcemanager.v1.projects.setOrgPolicy",
    ],
    "resources-deleted": [
        "cloudresourcemanager.v3.projects.delete",
        "cloudresourcemanager.v3.folders.delete",
        "DeleteProject",
        "DestroyCryptoKeyVersion",
        "google.cloud.secretmanager.v1.SecretManagerService.DeleteSecret",
        "google.cloud.gkebackup.v1.BackupForGKE.DeleteBackup",
        "google.cloud.gkebackup.v1.BackupForGKE.DeleteBackupPlan",
    ],
}
HARMLESS = [
    "cloudresourcemanager.v3.projects.undelete",
    "UndeleteProject",
    "cloudresourcemanager.v3.organizations.getIamPolicy",
    "google.logging.v2.ConfigServiceV2.GetSink",
    "google.iam.v1.WorkloadIdentityPools.GetWorkloadIdentityPoolProvider",
    "google.cloud.orgpolicy.v2.OrgPolicy.GetEffectivePolicy",
    "google.monitoring.v3.AlertPolicyService.ListAlertPolicies",
]


@pytest.mark.parametrize("key", EVENTS)
def test_filters_match_published_event_names(key: str) -> None:
    """Checks only the names. Nothing here shows how Cloud Logging evaluates a filter."""
    patterns = re.findall(r'methodName=~"([^"]+)"', BASELINE[key]["filter"])
    for name in EVENTS[key]:
        assert any(re.search(pattern, name) for pattern in patterns), name
    for name in HARMLESS:
        assert not any(re.search(pattern, name) for pattern in patterns), name


@pytest.fixture
def cloud(real: Harness) -> Harness:
    projects = {key: f"customer-a-{key}-x1" for key in ("logs", "sec", "netp")}
    for number, project_id in enumerate(projects.values(), 700000000001):
        real.gcs.projects[project_id] = {"projectId": project_id, "projectNumber": str(number)}
    topic = "projects/customer-a-sec-x1/topics/security-findings"
    real.publish("hierarchy", {"folder_ids": {}})
    real.publish("org-policy", {"enforced_constraints": [], "exceptions": {}})
    real.publish("projects", {"project_ids": projects, "project_numbers": {}})
    real.publish("iam", {"deployers": ["observability"]})
    real.publish("audit-kms", {"audit_bucket_id": BUCKET, "audit_sink_id": "x", "key_ids": {}})
    real.publish(
        "security", {"findings_topic_id": topic, "secret_ids": {}, "image_repository_urls": {}}
    )
    real.configure("access", {"groups": {}, "break_glass_accounts": ["bg@example.com"]})
    return real


@needs_tools
def test_every_alert_reaches_the_customer(cloud: Harness) -> None:
    cloud.deploy("1", "monitoring")
    fake = cloud.gcs.monitoring
    channels = fake.of("notificationChannels")
    assert set(channels) == {"cloud-alerts@example.com"}
    alerts = fake.of("alertPolicies")
    titles = {alert["title"] for alert in BASELINE.values()}
    assert set(alerts) == titles | {
        "New serious security findings",
        "Audit logs stopped arriving",
        "Cluster backup failed",
    }
    for alert in alerts.values():
        assert alert["enabled"] is True
        assert alert["notificationChannels"] == [channels["cloud-alerts@example.com"]["name"]]
        assert alert["documentation"]["content"]
    metrics = fake.of("metrics")
    assert set(metrics) == {f"foundation-{key}" for key in BASELINE}
    assert {metric["bucketName"] for metric in metrics.values()} == {BUCKET}
    assert '"bg@example.com"' in metrics["foundation-break-glass-used"]["filter"]
    assert fake.scope == {LOGS: {"700000000002", "700000000003"}}, "the others, not itself"
    assert set(fake.of("dashboards")) == {"Foundation overview"}
    assert not cloud.plan("2", "monitoring")["needs_apply"]


@needs_tools
def test_silence_is_noticed_for_frequent_backups(cloud: Harness) -> None:
    cloud.configure("backup", {"profile": "CRITICAL", "retention_days": 7})
    cloud.deploy("1", "monitoring")
    alert = cloud.gcs.monitoring.of("alertPolicies")["Cluster backups stopped"]
    absent = alert["conditions"][0]["conditionAbsent"]
    assert absent["duration"] == "7200s"
    counted = absent["aggregations"][0]
    assert counted["crossSeriesReducer"] == "REDUCE_COUNT"
    # One stopped plan must not hide behind another that still works.
    assert counted["groupByFields"] == ["resource.label.backup_plan_id"]
    assert not cloud.plan("2", "monitoring")["needs_apply"]


@needs_tools
def test_an_address_can_be_replaced(cloud: Harness) -> None:
    cloud.deploy("1", "monitoring")
    cloud.configure("monitoring", {"alert_emails": ["new@example.com"]})
    cloud.deploy("2", "monitoring")
    channels = cloud.gcs.monitoring.of("notificationChannels")
    assert set(channels) == {"new@example.com"}
    used = [a["notificationChannels"] for a in cloud.gcs.monitoring.of("alertPolicies").values()]
    assert used == [[channels["new@example.com"]["name"]]] * len(used)


@needs_tools
def test_an_alert_cannot_be_dropped(cloud: Harness) -> None:
    cloud.deploy("1", "monitoring")
    cloud.configure("access", {"break_glass_accounts": []})
    with pytest.raises((PipelineError, TerraformError), match=r"CRITICAL-DELETE|destroy"):
        cloud.plan("2", "monitoring")


@needs_tools
def test_run_again_when_google_does_not_know_a_metric_yet(cloud: Harness) -> None:
    planned = cloud.plan("1", "monitoring")
    cloud.gcs.monitoring.metrics_ready = False
    with pytest.raises(TerraformError, match="Cannot find metric"):
        cloud.pipeline("1", "monitoring").apply(planned["manifest_sha256"], ["reviewer"])
    cloud.gcs.monitoring.metrics_ready = True
    cloud.deploy("2", "monitoring")
    assert len(cloud.gcs.monitoring.of("alertPolicies")) == len(BASELINE) + 3


@needs_tools
@pytest.mark.parametrize(
    ("file", "old", "new"),
    [
        ("modules/observability/alerting/main.tf", "= each.value.filter", '= "severity=ERROR"'),
        ("modules/observability/alerting/main.tf", "= var.log_bucket", "= null"),
        ("modules/observability/alerting/main.tf", "threshold_value = 0", "threshold_value = 9"),
        (
            "modules/observability/alerting/main.tf",
            "for email in sort(var.emails) :",
            "for email in [] :",
        ),
        (
            "modules/observability/alerting/main.tf",
            "{ email_address = each.value }",
            '{ email_address = "someone@else.example" }',
        ),
        ("roots/monitoring/main.tf", 'project_ids["logs"]', 'project_ids["sec"]'),
    ],
)
def test_changed_terraform_code_cannot_weaken_it(
    cloud: Harness, tmp_path: Path, file: str, old: str, new: str
) -> None:
    copy = tmp_path / "framework"
    for name in ("roots", "modules", "baselines"):
        ignore = shutil.ignore_patterns(".terraform")
        shutil.copytree(FRAMEWORK_ROOT / name, copy / name, ignore=ignore)
    changed = copy / file
    assert old in changed.read_text()
    changed.write_text(changed.read_text().replace(old, new))
    pipeline = replace(cloud.pipeline("1", "monitoring"), roots=copy / "roots")
    with pytest.raises(PipelineError, match="ALERTS"):
        pipeline.plan()
