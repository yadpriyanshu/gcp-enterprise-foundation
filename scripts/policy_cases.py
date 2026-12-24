"""Run a real plan, and copies with one deliberate violation each, through check-plan.sh."""

import json
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml

from foundationctl.compliance import conditioned_access

ROOT = Path(__file__).resolve().parents[1]
CUSTOMER = ROOT / "examples" / "customers" / "customer-a.yaml"
Plan = dict[str, Any]


def first(plan: Plan, kind: str) -> Any:
    return next(rc["change"] for rc in plan["resource_changes"] if rc["type"] == kind)


def after(kind: str, key: str, value: Any) -> Callable[[Plan], None]:
    return lambda plan: first(plan, kind)["after"].update({key: value})


def unknown(kind: str, key: str) -> Callable[[Plan], None]:
    def change(plan: Plan) -> None:
        first(plan, kind)["after"].pop(key, None)
        first(plan, kind)["after_unknown"][key] = True

    return change


def replace(plan: Plan) -> None:
    first(plan, "google_storage_bucket")["actions"] = ["delete", "create"]


def federated(plan: Plan) -> list[Any]:
    kind = "google_service_account_iam_member"
    return [rc["change"] for rc in plan["resource_changes"] if rc["type"] == kind]


def settle(plan: Plan) -> Plan:
    """The plan as it looks once the identity project exists and its number is known."""
    pool = "projects/123456789012/locations/global/workloadIdentityPools/github"
    plan = deepcopy(plan)
    for change in federated(plan):
        change["after"]["member"] = (
            f"principalSet://iam.googleapis.com/{pool}/attribute.environment/x"
        )
        change["after_unknown"].pop("member", None)
    return plan


BUCKET, GRANT = "google_storage_bucket", "google_organization_iam_member"
PROVIDER = "google_iam_workload_identity_pool_provider"
CASES: dict[str, tuple[Callable[[Plan], None], str | None]] = {
    "compliant plan": (lambda plan: None, None),
    "public bucket": (after(BUCKET, "public_access_prevention", "inherited"), "STORAGE-PUBLIC"),
    "unknown bucket setting": (unknown(BUCKET, "public_access_prevention"), "STORAGE-PUBLIC"),
    "bucket outside allowed regions": (after(BUCKET, "location", "US"), "REGION"),
    "bucket without labels": (after(BUCKET, "labels", None), "LABELS"),
    "public organization grant": (after(GRANT, "member", "allUsers"), "IAM-PUBLIC"),
    "owner grant": (after(GRANT, "role", "roles/owner"), "IAM-BASIC-ROLE"),
    "federation open to any repository": (
        after(PROVIDER, "attribute_condition", ""),
        "WIF-CONDITION",
    ),
    "bucket replacement": (replace, "CRITICAL-DELETE"),
    "partial plan": (lambda plan: plan.update(complete=False), "PLAN-INCOMPLETE"),
    "failed plan": (lambda plan: plan.update(errored=True), "PLAN-INVALID"),
}


def run(name: str, original: Plan, work: Path) -> str | None:
    change, expected = CASES[name]
    plan = deepcopy(original)
    change(plan)
    path = work / f"{name.replace(' ', '-')}.json"
    path.write_text(json.dumps(plan))
    command = [str(ROOT / "scripts" / "check-plan.sh"), str(path), str(CUSTOMER)]
    result = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603
    output = result.stdout + result.stderr
    if expected is None:
        return None if result.returncode == 0 else f"{name}: should pass\n{output}"
    # Exactly the intended rule must fire, so a broken policy cannot pass by accident.
    failures = [line for line in output.splitlines() if line.startswith("FAIL")]
    if result.returncode == 1 and failures and all(f"[{expected}]" in line for line in failures):
        return None
    return f"{name}: expected only {expected}\n{output[:2000]}"


def first_run_problem(original: Plan, work: Path) -> str | None:
    """On the first run the project number is unknown, so each federated grant is reported.

    Nothing else may be reported. bootstrap/README.md tells the administrator to expect this.
    """
    path = work / "first-run.json"
    path.write_text(json.dumps(original))
    command = [str(ROOT / "scripts" / "check-plan.sh"), str(path), str(CUSTOMER)]
    result = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603
    failures = [line for line in result.stdout.splitlines() if line.startswith("FAIL")]
    known = [line for line in failures if "federated[" in line and "[IAM-PUBLIC]" in line]
    if len(failures) == len(known) == len(federated(original)):
        return None
    return f"first run: unexpected findings\n{result.stdout[:2000]}"


def scan_problem(plan: Plan) -> str | None:
    """The compliance scan must expect exactly the access that bootstrap grants, no more."""
    granted: dict[str, set[str]] = {}
    limits: dict[str, set[str]] = {}
    organization_id = ""
    for rc in plan["resource_changes"]:
        if rc["type"] != GRANT:
            continue
        grant = rc["change"]["after"]
        organization_id = grant["org_id"]
        account = re.sub(r"^serviceAccount:(.+)@.*$", r"\1", grant["member"])
        role = re.sub(r"^organizations/[0-9]+/roles/", "", grant["role"])
        granted.setdefault(account, set()).add(role)
        for condition in grant["condition"]:
            limits.setdefault(account, set()).add(condition["expression"])
    baseline = yaml.safe_load((ROOT / "baselines" / "compliance.yaml").read_text())
    expected = {name: set(roles) for name, roles in baseline["organization_access"].items()}
    wanted = conditioned_access(organization_id)
    if granted == expected and limits == wanted:
        return None
    differ = {k for k in wanted.keys() | limits.keys() if wanted.get(k) != limits.get(k)}
    return f"compliance.yaml differs from bootstrap: {granted} {expected} conditions: {differ}"


def main() -> int:
    original = json.loads(Path(sys.argv[1]).read_text())
    settled = settle(original)
    with tempfile.TemporaryDirectory() as work, ThreadPoolExecutor(4) as pool:
        problems = [p for p in pool.map(lambda n: run(n, settled, Path(work)), CASES) if p]
        if problem := first_run_problem(original, Path(work)):
            problems.append(problem)
    if problem := scan_problem(original):
        problems.append(problem)
    print("\n".join(problems) or f"{len(CASES) + 2} real-plan cases behaved as expected")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
