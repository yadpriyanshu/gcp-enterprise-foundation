"""The verification stage, against local fakes of Cloud Storage and Cloud Monitoring."""

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from harness import TOKEN, Harness

from foundationctl import verify
from foundationctl.cli import main
from foundationctl.drift import drift_result
from foundationctl.gcs import Storage
from foundationctl.graph import roots_for
from foundationctl.loading import FRAMEWORK_ROOT, load_yaml
from foundationctl.metrics import Metrics
from foundationctl.pipeline import Run, Target, load_target

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
RUN = Run("9", "a" * 40, "f" * 40, "starter")
RECORDS = "customer-a-stat-x1-records"
SCANS = f"{RECORDS}/scans/gh-7"
AUDIT = "logging.googleapis.com/user/foundation-scan-stopped"
STORED = "bigquery.googleapis.com/storage/stored_bytes"
READY = "kubernetes.io/node/status_condition"
BACKUPS = "gkebackup.googleapis.com/backup_completion_times"

Change = Callable[[Harness], object]


def target(h: Harness) -> Target:
    return load_target(h.repo, "", scan=True)


def put(h: Harness, key: str, document: dict[str, Any]) -> None:
    h.gcs.objects[key] = (json.dumps(document).encode(), 1)


def edit(h: Harness, key: str, **changes: Any) -> None:
    put(h, key, h.gcs.json(key) | changes)


def drop(h: Harness, metric: str, **labels: str) -> None:
    """Remove the series of one metric that carry these labels."""

    def same(item: dict[str, Any]) -> bool:
        carried = item["metric"]["labels"] | item["resource"]["labels"]
        return bool(item["metric"]["type"] == metric) and labels.items() <= carried.items()

    fake = h.gcs.monitoring
    assert any(same(item) for item in fake.series)
    fake.series = [item for item in fake.series if not same(item)]


def cost(
    h: Harness, table: str, old: str, new: str, *, first: str = "2026-12-20T12:30:00Z"
) -> None:
    place = {"project_id": "customer-a-fin-x1", "dataset_id": "billing_export"}
    kind = "bigquery_dataset"
    fake = h.gcs.monitoring
    fake.measure(STORED, kind, {"int64Value": new}, "2026-12-23T10:00:00Z", table=table, **place)
    points = fake.series[-1]["points"]
    points.append({"interval": {"endTime": first}, "value": {"int64Value": old}})


def nodes(h: Harness, name: str, status: str = "True", **place: str) -> None:
    where = {"project_id": "customer-a-prod-x1", "location": "asia-south1", "cluster_name": "prod"}
    labels = {**where, **place, "node_name": name, "condition": "Ready", "status": status}
    h.gcs.monitoring.measure(
        READY, "k8s_node", {"boolValue": True}, "2026-12-23T11:58:00Z", **labels
    )


def backup(h: Harness, time: str, state: str = "SUCCEEDED") -> None:
    value = {"distributionValue": {"count": "1", "mean": 90}}
    kind = "gkebackup.googleapis.com/BackupPlan"
    h.gcs.monitoring.measure(BACKUPS, kind, value, time, state=state, backup_plan_id="prod")


@pytest.fixture
def live(h: Harness) -> Harness:
    """A complete foundation with one cluster in which everything works."""
    path = h.repo / "customer.yaml"
    document = yaml.safe_load(path.read_text())
    example = load_yaml(FRAMEWORK_ROOT / "examples/customers/customer-a.yaml")
    assert example["spec"]["gke"]["enabled"]
    document["spec"] = example["spec"]
    document["spec"]["gke"]["environments"] = ["prod"]
    path.write_text(yaml.safe_dump(json.loads(json.dumps(document))))

    cluster = "projects/customer-a-prod-x1/locations/asia-south1/clusters/prod"
    plan = "projects/customer-a-bkup-x1/locations/asia-south1/backupPlans/prod"
    outputs: dict[str, dict[str, Any]] = {
        "projects": {"project_ids": {"logs": "customer-a-logs-x1"}},
        "finops": {"billing_dataset_id": "projects/customer-a-fin-x1/datasets/billing_export"},
        "gke/prod": {"cluster_id": cluster},
        "backup": {"backup_plan_ids": {"prod": plan}},
    }
    record = {
        "schema_version": "1.0",
        "deployment_id": "gh-0",
        "customer_id": "customer-a",
        "commit": "a" * 40,
        "framework_commit": "f" * 40,
        "framework_version": "0.1.0",
        "requested_by": "starter",
        "approved_by": ["reviewer"],
        "github_run_id": "0",
        "created_at": "2026-12-22T23:00:00Z",
        "recorded_at": "2026-12-23T00:00:00Z",
        "plan_sha256": "0" * 64,
        "changes": [],
        "state": "SUCCEEDED",
    }
    roots = roots_for(target(h).config)
    assert "backup" in roots
    for root in roots:
        h.publish(root, outputs.get(root, {}))
        put(h, f"{RECORDS}/{root}/gh-0/result.json", record | {"root": root})
    scan = {
        "schema_version": "1.0",
        "scan_id": "gh-7",
        "customer_id": "customer-a",
        "commit": "a" * 40,
        "framework_commit": "f" * 40,
        "framework_version": "0.1.0",
        "recorded_at": "2026-12-23T01:30:00Z",
        "outcome": "clean",
        "drift": [drift_result(root, "CLEAN") for root in roots],
        "findings": [],
        "notices": [],
        "problems": [],
    }
    put(h, f"{SCANS}-clean.json", scan)
    # Older by number, although its name sorts last. It must not be chosen.
    put(h, f"{RECORDS}/scans/gh-6-findings.json", scan | {"scan_id": "gh-6"})
    h.gcs.page = 1
    h.gcs.monitoring.measure(
        AUDIT,
        "logging_bucket",
        {"int64Value": "1"},
        "2026-12-23T01:31:00Z",
        principal="tf-verifier",
    )
    cost(h, "gcp_billing_export_v1_" + billing(h), "100", "200")
    nodes(h, "n1")
    nodes(h, "n2")
    backup(h, "2026-12-23T11:30:00Z")
    return h


def billing(h: Harness) -> str:
    return target(h).config.spec.organization.billing_account_id.replace("-", "_")


def look(h: Harness) -> dict[str, Any]:
    storage = Storage(TOKEN, h.gcs.url, attempts=1)
    metrics = Metrics(TOKEN, f"{h.gcs.url}/monitoring", 1)
    items = verify.Verification(target(h), storage, metrics, RUN).checks(NOW)
    return verify.build(target(h), RUN, items, NOW)


def bad(h: Harness) -> list[tuple[str, str, str]]:
    checks = look(h)["checks"]
    return [(c["check"], c["resource"], c["status"]) for c in checks if c["status"] != "PASSED"]


def test_everything_works(live: Harness) -> None:
    record = look(live)
    assert bad(live) == []
    assert record["outcome"] == "verified"
    assert {c["check"] for c in record["checks"]} == {
        "DEPLOYED",
        "SCAN",
        "AUDIT-LOGS",
        "COST-DATA",
        "CLUSTER",
        "BACKUP",
    }
    text = verify.summary(record)
    assert "2 nodes are ready" in text
    assert "does not prove" in text


def test_clusters_and_backups_are_checked_only_when_used(live: Harness) -> None:
    path = live.repo / "customer.yaml"
    document = yaml.safe_load(path.read_text())
    document["spec"]["gke"] = {"enabled": False}
    path.write_text(yaml.safe_dump(document))
    record = look(live)
    assert record["outcome"] == "verified"
    assert not {"CLUSTER", "BACKUP"} & {c["check"] for c in record["checks"]}


INTERFACES = "customer-a-stat-x1-interfaces"
IAM = f"{RECORDS}/iam/gh-0/result.json"


@pytest.mark.parametrize(
    ("change", "status"),
    [
        (lambda h: h.gcs.objects.pop(f"{INTERFACES}/iam/interface.json"), "FAILED"),
        (lambda h: edit(h, IAM, state="FAILED"), "FAILED"),
        (lambda h: h.gcs.objects.pop(IAM), "UNKNOWN"),
        (lambda h: edit(h, IAM, root="hierarchy"), "UNKNOWN"),
        (lambda h: edit(h, IAM, customer_id="customer-b"), "UNKNOWN"),
        (lambda h: edit(h, f"{INTERFACES}/iam/interface.json", customer_id="other"), "UNKNOWN"),
        (lambda h: h.gcs.objects.update({IAM: (b"[", 1)}), "UNKNOWN"),
        (lambda h: h.gcs.objects.update({IAM: (b"[1]", 1)}), "UNKNOWN"),
    ],
)
def test_deployment_that_is_missing_or_unproven(live: Harness, change: Change, status: str) -> None:
    change(live)
    assert bad(live) == [("DEPLOYED", "iam", status)]


def drift_of(h: Harness, **changes: Any) -> None:
    drift = h.gcs.json(f"{SCANS}-clean.json")["drift"]
    drift[3] |= changes
    edit(h, f"{SCANS}-clean.json", drift=drift)


@pytest.mark.parametrize(
    ("change", "status"),
    [
        (lambda h: h.gcs.objects.pop(f"{SCANS}-clean.json"), "FAILED"),
        (lambda h: put(h, f"{SCANS}-incomplete.json", {}), "FAILED"),
        (lambda h: put(h, f"{RECORDS}/scans/gh-10-findings.json", {}), "FAILED"),
        (lambda h: edit(h, f"{SCANS}-clean.json", recorded_at="2026-12-22T09:00:00Z"), "FAILED"),
        (lambda h: edit(h, f"{SCANS}-clean.json", recorded_at="2026-12-24T09:00:00Z"), "FAILED"),
        (lambda h: edit(h, f"{SCANS}-clean.json", recorded_at="2026-12-23T00:00:00Z"), "FAILED"),
        (lambda h: edit(h, f"{SCANS}-clean.json", commit="b" * 40), "FAILED"),
        (lambda h: edit(h, f"{SCANS}-clean.json", framework_commit="b" * 40), "FAILED"),
        (lambda h: edit(h, f"{SCANS}-clean.json", customer_id="customer-b"), "UNKNOWN"),
        (lambda h: edit(h, f"{SCANS}-clean.json", drift=[]), "FAILED"),
        (lambda h: drift_of(h, status="PENDING"), "FAILED"),
        (lambda h: drift_of(h, pending=[{"address": "a.b", "actions": ["update"]}]), "FAILED"),
    ],
)
def test_scan_must_cover_what_is_deployed(live: Harness, change: Change, status: str) -> None:
    change(live)
    assert bad(live) == [
        ("SCAN", "all roots", status),
        ("AUDIT-LOGS", "audit log bucket", "UNKNOWN"),
    ]


def other_account(h: Harness) -> None:
    drop(h, STORED)
    cost(h, "gcp_billing_export_v1_000000_000000_000000", "1", "2")


def replace_costs(h: Harness, old: str, new: str, first: str = "2026-12-20T12:30:00Z") -> None:
    drop(h, STORED)
    cost(h, "gcp_billing_export_v1_" + billing(h), old, new, first=first)


def table_gone(h: Harness) -> None:
    points = h.gcs.monitoring.series
    item = next(i for i in points if i["metric"]["type"] == STORED)
    item["points"][0]["interval"]["endTime"] = "2026-12-22T20:00:00Z"


def not_ready(h: Harness) -> None:
    drop(h, READY)
    nodes(h, "n1", status="Unknown")
    nodes(h, "n2", cluster_name="other")
    nodes(h, "n3", project_id="customer-a-npd-x1")


def old_backup(h: Harness) -> None:
    drop(h, BACKUPS)
    backup(h, "2026-12-20T11:30:00Z")
    backup(h, "2026-12-23T11:30:00Z", state="FAILED")


@pytest.mark.parametrize(
    ("change", "check"),
    [
        (lambda h: drop(h, AUDIT), "AUDIT-LOGS"),
        (lambda h: drop(h, STORED), "COST-DATA"),
        (other_account, "COST-DATA"),
        (lambda h: replace_costs(h, "0", "0"), "COST-DATA"),
        (lambda h: replace_costs(h, "200", "200"), "COST-DATA"),
        (table_gone, "COST-DATA"),
        (not_ready, "CLUSTER"),
        (lambda h: drop(h, BACKUPS), "BACKUP"),
        (old_backup, "BACKUP"),
    ],
)
def test_service_that_does_not_work_fails(live: Harness, change: Change, check: str) -> None:
    change(live)
    assert [(name, status) for name, _, status in bad(live)] == [(check, "FAILED")]
    assert look(live)["outcome"] == "failed"


def test_scan_event_before_the_scan_does_not_count(live: Harness) -> None:
    drop(live, AUDIT)
    value = {"int64Value": "1"}
    live.gcs.monitoring.measure(AUDIT, "logging_bucket", value, "2026-12-23T01:00:00Z")
    live.gcs.monitoring.measure(
        AUDIT, "logging_bucket", {"int64Value": "0"}, "2026-12-23T01:31:00Z"
    )
    assert bad(live) == [("AUDIT-LOGS", "audit log bucket", "FAILED")]


def test_new_cost_table_has_nothing_to_compare(live: Harness) -> None:
    replace_costs(live, "200", "200", first="2026-12-23T08:00:00Z")
    assert bad(live) == []


@pytest.mark.parametrize("partial", [{"executionErrors": [{"code": 4}]}, {"unreachable": ["x"]}])
def test_incomplete_answer_is_never_a_result(live: Harness, partial: dict[str, Any]) -> None:
    live.gcs.monitoring.partial = partial
    assert {status for *_, status in bad(live)} == {"UNKNOWN"}
    assert look(live)["outcome"] == "incomplete"


def test_refused_access_is_unknown(live: Harness) -> None:
    live.gcs.monitoring.reader = "nobody"
    assert [name for name, *_ in bad(live)] == ["AUDIT-LOGS", "COST-DATA", "CLUSTER", "BACKUP"]
    text = verify.summary(look(live))
    assert "HTTP 403" in text
    assert text.index("UNKNOWN") < text.index("PASSED")


@pytest.fixture
def job(live: Harness, monkeypatch: pytest.MonkeyPatch) -> Harness:
    values = {
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_RUN_ID": "9",
        "GITHUB_SHA": "a" * 40,
        "GITHUB_ACTOR": "starter",
        "GITHUB_STEP_SUMMARY": str(live.tmp / "summary"),
        "GOOGLE_ACCESS_TOKEN": TOKEN,
        "FRAMEWORK_COMMIT": "f" * 40,
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    url = live.gcs.url

    class Clock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> datetime:  # type: ignore[override]
            return NOW

    monkeypatch.setattr("foundationctl.cli.datetime", Clock)
    monkeypatch.setattr("foundationctl.cli.Storage", lambda token: Storage(token, url, 1))
    monkeypatch.setattr(
        "foundationctl.cli.Metrics", lambda token: Metrics(token, f"{url}/monitoring", 1)
    )
    return live


def test_command_saves_the_result(job: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    before = set(job.gcs.objects)
    assert main(["scan", "verify", str(job.repo)]) == 0
    name = f"{RECORDS}/scans/verification-gh-9-verified.json"
    assert set(job.gcs.objects) - before == {name}
    assert job.gcs.json(name)["requested_by"] == "starter"

    drop(job, BACKUPS)
    monkeypatch.setenv("GITHUB_RUN_ID", "10")
    assert main(["scan", "verify", str(job.repo)]) == 1
    record = job.gcs.json(f"{RECORDS}/scans/verification-gh-10-failed.json")
    assert TOKEN not in json.dumps(record) + (job.tmp / "summary").read_text()
    # A saved verification is not taken for a scan.
    assert ("SCAN", "all roots", "FAILED") not in bad(job)


def test_verification_records_do_not_trigger_or_calm_scan_alerts() -> None:
    alerts = load_yaml(FRAMEWORK_ROOT / "baselines/alerts.yaml")["alerts"]
    for key in ("scan-stopped", "scan-findings", "scan-incomplete"):
        text = alerts[key]["filter"].replace("{customer}", "c").replace("{suffix}", "x")
        pattern = re.search(r'resourceName=~"([^"]+)"', text)
        assert pattern
        for outcome in ("verified", "failed", "incomplete"):
            name = f"verification-gh-7-{outcome}.json"
            path = f"projects/_/buckets/c-stat-x-records/objects/scans/{name}"
            assert not re.search(pattern[1], path)


def test_audit_check_uses_the_metric_that_monitoring_creates() -> None:
    alerts = load_yaml(FRAMEWORK_ROOT / "baselines/alerts.yaml")["alerts"]
    module = (FRAMEWORK_ROOT / "modules/observability/alerting/main.tf").read_text()
    assert "scan-stopped" in alerts
    assert '"foundation-${each.key}"' in module
    assert AUDIT.endswith("/foundation-scan-stopped")


def test_workflow_only_reads() -> None:
    folder: Path = FRAMEWORK_ROOT / ".github/workflows"
    jobs = yaml.safe_load((folder / "reusable-verify.yml").read_text())["jobs"]
    assert list(jobs) == ["verify"]
    assert jobs["verify"]["environment"] == "scan"
    assert jobs["verify"]["permissions"] == {"contents": "read", "id-token": "write"}
