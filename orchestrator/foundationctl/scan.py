"""Combines drift and compliance results into one record, one summary and one GitHub issue."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from foundationctl import __version__
from foundationctl.compliance import Compliance, ComplianceError, Inventory, Report
from foundationctl.gcs import CloudError, Storage
from foundationctl.github import code_block
from foundationctl.graph import roots_for
from foundationctl.loading import schema_issues
from foundationctl.pipeline import TIME_FORMAT, PipelineError, Run, Target

TITLE = "Drift and compliance scan needs attention"

Record = dict[str, Any]


def _published(target: Target, storage: Storage, root: str) -> dict[str, Any] | None:
    body = storage.read(target.bucket("interfaces"), f"{root}/interface.json")
    if body is None:
        return None
    document = json.loads(body)
    if schema_issues("interface", document) or document["customer_id"] != target.customer_id:
        raise ComplianceError(f"the published interface of {root} is invalid")
    outputs: dict[str, Any] = document["outputs"]
    return outputs


def live(target: Target, storage: Storage, inventory: Inventory, now: datetime) -> Report:
    try:
        projects = _published(target, storage, "projects") or {"project_ids": {}}
        policies = _published(target, storage, "org-policy")
        ids = dict(projects["project_ids"])
    except (CloudError, ComplianceError, KeyError, ValueError) as error:
        return Report([], [], [f"live checks: {error}"])
    return Compliance(
        target, inventory, ids, policies_deployed=policies is not None, today=now.date()
    ).run()


def _drift(target: Target, results: Path) -> tuple[list[Record], list[str]]:
    """Results of the drift jobs. A job that left none has not checked its root."""
    found: dict[str, Record] = {}
    for path in sorted(results.glob("*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        found[document["root"]] = document
    problems = []
    for root in roots_for(target.config):
        if root not in found:
            problems.append(f"{root}: the drift check did not finish")
        elif found[root]["status"] == "FAILED":
            problems.append(f"{root}: {found[root].get('error', 'the drift check failed')}")
    return [found[root] for root in roots_for(target.config) if root in found], problems


def build(target: Target, run: Run, results: Path, report: Report, now: datetime) -> Record:
    drift, problems = _drift(target, results)
    problems += report.problems
    bad = report.findings or any(item["status"] == "DRIFTED" for item in drift)
    record = {
        "schema_version": "1.0",
        "scan_id": f"gh-{run.run_id}",
        "customer_id": target.customer_id,
        "commit": run.commit,
        "framework_commit": run.framework_commit,
        "framework_version": __version__,
        "recorded_at": now.strftime(TIME_FORMAT),
        "outcome": "incomplete" if problems else "findings" if bad else "clean",
        "drift": drift,
        "findings": report.findings,
        "notices": report.notices,
        "problems": problems,
    }
    if schema_issues("scan", record):
        raise PipelineError("the scan record is invalid")
    return record


def store(target: Target, storage: Storage, record: Record) -> None:
    """Save the record. Alerts read the outcome from this name in the audit log."""
    names = {record["outcome"]}
    # What was found must raise its own alert even when something else could not be checked.
    if record["findings"] or any(item["status"] == "DRIFTED" for item in record["drift"]):
        names.add("findings")
    body = json.dumps(record, indent=2, sort_keys=True).encode()
    for name in sorted(names):
        storage.write(target.bucket("records"), f"scans/{record['scan_id']}-{name}.json", body)


def summary(target: Target, record: Record) -> str:
    """What GitHub shows: names, roles and counts. Never values or who holds access."""
    lines = [f"## {record['customer_id']}: scan {record['scan_id']} is {record['outcome']}", ""]
    if record["problems"]:
        lines += ["**Not checked.** Nothing is known about these until a scan completes:", ""]
        lines += code_block(record["problems"])
    drifted = [item for item in record["drift"] if item["status"] == "DRIFTED"]
    if drifted:
        lines += ["**Changed outside Terraform,** and what the next deployment would do:", ""]
        for item in drifted:
            changes = [f"{'/'.join(c['actions']):<14} {c['address']}" for c in item["drifted"]]
            rules = [f"policy         {text}" for text in item["policy"]]
            lines += [f"`{item['root']}`", "", *code_block(changes + rules)]
    if record["findings"]:
        lines += ["**Found in the live organization:**", ""]
        lines += code_block([_line(item) for item in record["findings"]])
    waiting = [item for item in record["drift"] if item["pending"]]
    if waiting:
        lines += ["Merged but not deployed:", ""]
        lines += code_block([f"{item['root']}: {len(item['pending'])} changes" for item in waiting])
    absent = [item["root"] for item in record["drift"] if item["status"] == "NOT_DEPLOYED"]
    if absent:
        lines += [f"Not deployed yet: {', '.join(absent)}.", ""]
    if record["notices"]:
        lines += ["For information:", "", *code_block([_line(item) for item in record["notices"]])]
    where = f"gs://{target.bucket('records')}/scans/"
    lines += [f"Who holds the access listed is in the record, in `{where}`.", ""]
    return "\n".join(lines)


def _line(item: dict[str, Any]) -> str:
    people = f" ({len(item['members'])} members)" if item["members"] else ""
    return f"{item['check']:<20} {item['resource']}: {item['detail']}{people}"
