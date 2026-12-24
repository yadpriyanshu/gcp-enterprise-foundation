"""Stage 13: proves that a deployed foundation works, and keeps the result as evidence.

Each check looks for something that only happens when the service really runs. A setting that
exists proves nothing, and the scan already compares settings.
"""

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from foundationctl import __version__
from foundationctl.gcs import CloudError, Storage
from foundationctl.github import code_block
from foundationctl.graph import roots_for
from foundationctl.loading import schema_issues
from foundationctl.metrics import Metrics, Series
from foundationctl.pipeline import TIME_FORMAT, PipelineError, Run, Target
from foundationctl.validation import BACKUP_TARGETS

PASSED, FAILED, UNKNOWN = "PASSED", "FAILED", "UNKNOWN"
MAX_SCAN_AGE = timedelta(hours=26)  # Two scans run each day.
COST_WINDOW = timedelta(days=3)
SCAN_NAME = re.compile(r"scans/gh-([0-9]+)-(clean|findings|incomplete)[.]json")

Item = dict[str, str]
Answer = tuple[str, str]


class _UnknownError(Exception):
    """The check cannot be decided. The message is safe to show."""


def _time(text: str) -> datetime:
    return datetime.strptime(text, TIME_FORMAT).replace(tzinfo=UTC)


class Verification:
    def __init__(self, target: Target, storage: Storage, metrics: Metrics, run: Run) -> None:
        self.target, self.storage, self.metrics, self.run = target, storage, metrics, run
        self.interfaces: dict[str, dict[str, Any]] = {}
        self.items: list[Item] = []
        self.scan: dict[str, Any] | None = None

    def _check(self, name: str, resource: str, check: Callable[[], Answer]) -> None:
        try:
            status, detail = check()
        except (CloudError, _UnknownError) as error:
            status, detail = UNKNOWN, str(error)
        except (KeyError, TypeError, ValueError, IndexError, AttributeError) as error:
            # Never the message: it could hold content.
            status, detail = UNKNOWN, f"unexpected answer ({type(error).__name__})"
        self.items.append({"check": name, "resource": resource, "status": status, "detail": detail})

    def _json(self, kind: str, name: str) -> dict[str, Any] | None:
        body = self.storage.read(self.target.bucket(kind), name)
        return None if body is None else dict(json.loads(body))

    def _output(self, root: str, name: str) -> Any:
        if root not in self.interfaces:
            raise _UnknownError(f"{root} has no valid deployment")
        return self.interfaces[root]["outputs"][name]

    def _read(self, query: str, start: datetime, now: datetime) -> list[Series]:
        """The log project sees the measurements of every foundation project."""
        project = self._output("projects", "project_ids")["logs"]
        return self.metrics.read(project, query, start, now)

    def _deployed(self, root: str) -> Answer:
        document = self._json("interfaces", f"{root}/interface.json")
        if document is None:
            return FAILED, "not deployed"
        expected = (self.target.customer_id, root)
        if (
            schema_issues("interface", document)
            or (document["customer_id"], document["root"]) != expected
        ):
            return UNKNOWN, "its published interface is invalid"
        deployment = document["deployment_id"]
        record = self._json("records", f"{root}/{deployment}/result.json")
        if record is None:
            return UNKNOWN, f"{deployment} has no record"
        found = (record.get("customer_id"), record.get("root"), record.get("deployment_id"))
        if schema_issues("record", record) or found != (*expected, deployment):
            return UNKNOWN, f"the record of {deployment} is invalid"
        if record["state"] != "SUCCEEDED":
            return FAILED, f"{deployment} is {record['state']}"
        self.interfaces[root] = document
        return PASSED, deployment

    def _scanned(self, now: datetime) -> Answer:
        names = self.storage.names(self.target.bucket("records"), "scans/gh-")
        scans = [(int(m[1]), m[2]) for name in names if (m := SCAN_NAME.fullmatch(name))]
        if not scans:
            return FAILED, "no scan has finished; start Scan"
        newest = max(number for number, _ in scans)
        outcomes = sorted(outcome for number, outcome in scans if number == newest)
        if outcomes != ["clean"]:
            return FAILED, f"scan gh-{newest} is {' and '.join(outcomes)}"
        scan = self._json("records", f"scans/gh-{newest}-clean.json")
        if (
            scan is None
            or schema_issues("scan", scan)
            or scan["customer_id"] != self.target.customer_id
        ):
            return UNKNOWN, f"the record of scan gh-{newest} is invalid"
        done = _time(scan["recorded_at"])
        published = [_time(item["published_at"]) for item in self.interfaces.values()]
        if not timedelta(0) <= now - done <= MAX_SCAN_AGE:
            return FAILED, f"scan gh-{newest} is too old; start Scan"
        if any(time >= done for time in published):
            return FAILED, f"something was deployed after scan gh-{newest}; start Scan"
        versions = (scan["commit"], scan["framework_commit"])
        if versions != (self.run.commit, self.run.framework_commit):
            return FAILED, f"scan gh-{newest} checked another version; start Scan"
        statuses = {item["root"]: item for item in scan["drift"]}
        waiting = [
            root
            for root in roots_for(self.target.config)
            if root not in statuses
            or statuses[root]["status"] != "CLEAN"
            or statuses[root]["pending"]
        ]
        if waiting:
            return FAILED, f"not deployed as configured: {', '.join(waiting)}"
        self.scan = scan
        return PASSED, f"gh-{newest}"

    def _audited(self, now: datetime) -> Answer:
        """Follows one known event, the saving of the scan record, into the audit bucket."""
        if self.scan is None:
            raise _UnknownError("needs a clean scan of what is deployed")
        query = (
            'metric.type="logging.googleapis.com/user/foundation-scan-stopped" '
            'AND resource.type="logging_bucket"'
        )
        since = _time(self.scan["recorded_at"]) - timedelta(minutes=5)
        name = self.scan["scan_id"]
        if any(value > 0 for s in self._read(query, since, now) for _, value in s.points):
            return PASSED, f"the record of scan {name} was logged"
        return FAILED, f"the record of scan {name} has not been logged; allow 15 minutes"

    def _costs(self, now: datetime) -> Answer:
        dataset = self._output("finops", "billing_dataset_id").split("/")
        query = (
            'metric.type="bigquery.googleapis.com/storage/stored_bytes" '
            'AND resource.type="bigquery_dataset" '
            f'AND resource.labels.project_id="{dataset[1]}" '
            f'AND resource.labels.dataset_id="{dataset[-1]}"'
        )
        account = self.target.config.spec.organization.billing_account_id.replace("-", "_")
        exports = {
            s.labels.get("table", ""): s.points
            for s in self._read(query, now - COST_WINDOW, now)
            if s.labels.get("table", "").startswith("gcp_billing_export_v1_")
        }
        points = exports.get(f"gcp_billing_export_v1_{account}", [])
        if not points or points[0][1] <= 0:
            other = "; there is data of another billing account" if exports else ""
            return FAILED, f"no cost data has arrived{other}. Allow a day after switching it on"
        # Sizes are published up to 3 hours late.
        if now - points[0][0] > timedelta(hours=12):
            return FAILED, "the table with cost data is gone"
        (_, newest), (first, oldest) = points[0], points[-1]
        # A table younger than the window has nothing to be compared with yet.
        if newest <= oldest and now - first > COST_WINDOW - timedelta(hours=6):
            return FAILED, "no new cost data for 3 days"
        return PASSED, "cost data arrives"

    def _nodes(self, environment: str, now: datetime) -> Answer:
        parts = self._output(f"gke/{environment}", "cluster_id").split("/")
        query = (
            'metric.type="kubernetes.io/node/status_condition" AND resource.type="k8s_node" '
            f'AND resource.labels.project_id="{parts[1]}" '
            f'AND resource.labels.location="{parts[3]}" '
            f'AND resource.labels.cluster_name="{parts[5]}" '
            'AND metric.labels.condition="Ready" AND metric.labels.status="True"'
        )
        series = self._read(query, now - timedelta(minutes=10), now)
        ready = {s.labels["node_name"] for s in series if s.points and s.points[0][1] > 0}
        if not ready:
            return FAILED, "no node reports that it is ready"
        return PASSED, f"{len(ready)} nodes are ready"

    def _backed_up(self, environment: str, now: datetime) -> Answer:
        plan = self._output("backup", "backup_plan_ids")[environment].split("/")
        # Time for the backup itself comes on top of the target.
        target = BACKUP_TARGETS[self.target.config.spec.backup.profile]
        limit = timedelta(minutes=max(2 * target, 180))
        query = (
            'metric.type="gkebackup.googleapis.com/backup_completion_times" '
            'AND resource.type="gkebackup.googleapis.com/BackupPlan" '
            f'AND resource.labels.backup_plan_id="{plan[-1]}" '
            'AND metric.labels.state="SUCCEEDED"'
        )
        done = [
            time for s in self._read(query, now - limit, now) for time, value in s.points if value
        ]
        hours = int(limit.total_seconds() // 3600)
        if not done:
            return FAILED, f"no backup has succeeded in the last {hours} hours"
        return PASSED, f"last success {max(done).strftime(TIME_FORMAT)}"

    def checks(self, now: datetime) -> list[Item]:
        spec = self.target.config.spec
        roots = roots_for(self.target.config)
        for root in roots:
            self._check("DEPLOYED", root, lambda root=root: self._deployed(root))  # type: ignore[misc]
        self._check("SCAN", "all roots", lambda: self._scanned(now))
        self._check("AUDIT-LOGS", "audit log bucket", lambda: self._audited(now))
        self._check("COST-DATA", "billing export", lambda: self._costs(now))
        if spec.gke.enabled:
            for name in spec.gke.environments:
                self._check("CLUSTER", name, lambda name=name: self._nodes(name, now))  # type: ignore[misc]
                if "backup" in roots:
                    self._check("BACKUP", name, lambda name=name: self._backed_up(name, now))  # type: ignore[misc]
        return self.items


def build(target: Target, run: Run, items: list[Item], now: datetime) -> dict[str, Any]:
    statuses = {item["status"] for item in items}
    outcome = "failed" if FAILED in statuses else "incomplete" if statuses != {PASSED} else ""
    record = {
        "schema_version": "1.0",
        "verification_id": f"gh-{run.run_id}",
        "customer_id": target.customer_id,
        "commit": run.commit,
        "framework_commit": run.framework_commit,
        "framework_version": __version__,
        "requested_by": run.actor,
        "recorded_at": now.strftime(TIME_FORMAT),
        "outcome": outcome or "verified",
        "checks": items,
    }
    if schema_issues("verification", record):
        raise PipelineError("the verification record is invalid")
    return record


def store(target: Target, storage: Storage, record: dict[str, Any]) -> None:
    # In the folder that the verifier may add to. Alerts and scans look for other names.
    name = f"scans/verification-{record['verification_id']}-{record['outcome']}.json"
    body = json.dumps(record, indent=2, sort_keys=True).encode()
    storage.write(target.bucket("records"), name, body)


def summary(record: dict[str, Any]) -> str:
    title = f"## {record['customer_id']}: {record['outcome']}"
    lines = [
        f"{item['status']:<8} {item['check']:<11} {item['resource']}: {item['detail']}"
        for item in sorted(record["checks"], key=lambda item: item["status"] == PASSED)
    ]
    limits = (
        "This does not prove that alert emails arrive, that a backup can be restored, "
        "or that applications work."
    )
    return "\n".join([title, "", *code_block(lines), limits, ""])
