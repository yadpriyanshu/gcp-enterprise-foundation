"""Compliance checks, the scan record and the GitHub issue, against local fakes."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fake_assets import MANAGER, ORG, FakeAssets
from harness import TOKEN, Harness

from foundationctl import scan
from foundationctl.cli import main
from foundationctl.compliance import Inventory, Report, backup_limit, iam_limits
from foundationctl.gcs import Storage
from foundationctl.github import keep_issue
from foundationctl.graph import roots_for
from foundationctl.loading import FRAMEWORK_ROOT, load_yaml
from foundationctl.pipeline import PipelineError, Run, Target, load_target

BASELINES = FRAMEWORK_ROOT / "baselines"
NOW = datetime(2026, 12, 23, 1, 23, tzinfo=UTC)
ORG_ID = ORG.removeprefix("organizations/")
PROJECT = f"//{MANAGER}/projects/customer-a-netp-x1"
BUCKET = "//storage.googleapis.com/some-bucket"
RUN = Run("7", "a" * 40, "f" * 40, "starter")


@pytest.fixture
def cloud(h: Harness) -> Harness:
    ids = {key: f"customer-a-{key}-x1" for key in ("logs", "netp")}
    h.publish("projects", {"project_ids": ids, "project_numbers": {}})
    h.publish("org-policy", {"enforced_constraints": [], "exceptions": {}})
    return h


@pytest.fixture
def assets(cloud: Harness) -> FakeAssets:
    return cloud.gcs.assets


def target(h: Harness) -> Target:
    return load_target(h.repo, "", scan=True)


def look(h: Harness) -> Report:
    storage = Storage(TOKEN, h.gcs.url, attempts=1)
    return scan.live(target(h), storage, Inventory(TOKEN, ORG, f"{h.gcs.url}/assets", 1), NOW)


def found(h: Harness) -> list[tuple[str, str]]:
    report = look(h)
    assert report.problems == []
    return [(item["check"], item["resource"]) for item in report.findings]


def allow(h: Harness, control: str, scope: str, expires: str = "2027-01-20") -> None:
    item = {
        "id": "EXC-0001",
        "control": control,
        "scope": scope,
        "justification": "Public website assets",
        "owner": "web-team",
        "approved_by": "security-reviewer",
        "approval_reference": "PR-42",
        "approved_on": "2026-12-01",
        "expires_on": expires,
    }
    (h.repo / "exceptions.yaml").write_text(yaml.safe_dump({"exceptions": [item]}))


def test_clean_organization(cloud: Harness) -> None:
    assert look(cloud) == Report([], [], [])
    assert cloud.gcs.tokens == {f"Bearer {TOKEN}"}


def test_public_access_needs_an_exception_for_its_place(cloud: Harness, assets: FakeAssets) -> None:
    assets.bind(BUCKET, "roles/storage.objectViewer", "allUsers", "user:a@example.com")
    report = look(cloud)
    assert report.findings == [
        {
            "check": "PUBLIC-ACCESS",
            "resource": BUCKET.removeprefix("//"),
            "detail": "roles/storage.objectViewer",
            "members": ["allUsers"],
        }
    ]
    for scope, count in {
        "projects/customer-a-netp-x1": 0,
        "folders/9": 0,
        "projects/customer-a-logs-x1": 1,
        "folders/8": 1,
    }.items():
        allow(cloud, "storage.publicAccessPrevention", scope)
        assert len(found(cloud)) == count, scope
    allow(cloud, "compute.requireOsLogin", "projects/customer-a-netp-x1")
    assert len(found(cloud)) == 1, "an exception to another control does not help"


def test_expired_exception_is_reported_and_no_longer_helps(
    cloud: Harness, assets: FakeAssets
) -> None:
    assets.bind(BUCKET, "roles/storage.objectViewer", "allAuthenticatedUsers")
    allow(cloud, "storage.publicAccessPrevention", "folders/9", "2026-12-20")
    assert [check for check, _ in found(cloud)] == ["EXCEPTION-EXPIRED", "PUBLIC-ACCESS"]
    with pytest.raises(PipelineError, match="expired"):
        load_target(cloud.repo, "hierarchy")


@pytest.mark.parametrize(
    ("role", "member", "condition", "reported"),
    [
        ("roles/orgpolicy.policyAdmin", "apply-orgpolicy", "", False),
        # Organization policies have a deployer of their own.
        ("roles/orgpolicy.policyAdmin", "apply-organization", "", True),
        (f"{ORG}/roles/foundationProjectDeployer", "apply-organization", "", False),
        (f"{ORG}/roles/foundationProjectDeployer", "apply-iam", "", True),
        ("organizations/9/roles/foundationProjectDeployer", "apply-organization", "", True),
        ("roles/resourcemanager.folderIamAdmin", "apply-iam", min(iam_limits(ORG_ID)), False),
        (f"{ORG}/roles/foundationBackupDeployer", "apply-backup", backup_limit(ORG_ID), False),
        (f"{ORG}/roles/foundationBackupDeployer", "apply-backup", "", True),
        ("roles/resourcemanager.folderIamAdmin", "apply-iam", "", True),
        ("roles/resourcemanager.folderIamAdmin", "apply-iam", "true", True),
        ("roles/viewer", "user:stranger@example.com", "", True),
        ("roles/resourcemanager.projectCreator", "domain:example.com", "", True),
        ("roles/resourcemanager.organizationAdmin", "user:Admin@example.com", "", False),
        ("roles/resourcemanager.organizationAdmin", "domain:admin@example.com", "", True),
        ("roles/owner", "group:bg@example.com", "", False),
        (
            "roles/securitycenter.serviceAgent",
            "serviceAccount:service-org-1@gcp-sa-x.iam.gserviceaccount.com",
            "",
            False,
        ),
        ("roles/owner", "serviceAccount:service-1@gcp-sa-x.iam.gserviceaccount.com", "", True),
        ("roles/x.serviceAgent", "serviceAccount:a@my-project.iam.gserviceaccount.com", "", True),
        ("roles/owner", "deleted:user:old@example.com?uid=1", "", False),
    ],
)
def test_organization_access(
    cloud: Harness, assets: FakeAssets, role: str, member: str, condition: str, reported: bool
) -> None:
    cloud.configure(
        "access",
        {
            "groups": {},
            "break_glass_accounts": ["bg@example.com"],
            "organization_admins": ["admin@example.com"],
        },
    )
    assets.bind(f"//{MANAGER}/{ORG}", role, member, condition=condition)
    assert [check for check, _ in found(cloud)] == ["ORGANIZATION-ACCESS"] * reported


@pytest.mark.parametrize(
    ("role", "member", "reported"),
    [
        ("roles/owner", "apply-gke", True),
        ("roles/editor", "apply-organization", True),
        ("roles/owner", "user:someone@example.com", True),
        ("roles/editor", "serviceAccount:4@cloudservices.gserviceaccount.com", False),
        ("roles/owner", "serviceAccount:4@cloudservices.gserviceaccount.com", True),
        ("roles/editor", "serviceAccount:4-compute@developer.gserviceaccount.com", True),
        ("roles/iam.serviceAccountTokenCreator", "group:devs@example.com", True),
        ("roles/viewer", "group:someone@example.com", False),
    ],
)
def test_powerful_roles(
    cloud: Harness, assets: FakeAssets, role: str, member: str, reported: bool
) -> None:
    assets.bind(PROJECT, role, member)
    assert [check for check, _ in found(cloud)] == ["PRIVILEGED-ROLE"] * reported


def test_creator_access_blocks_a_clean_scan_until_someone_removes_it(
    cloud: Harness, assets: FakeAssets
) -> None:
    # What Google gives a project's creator. Deny rules cancel most of it, but not all.
    assets.bind(PROJECT, "roles/owner", "apply-organization")
    report = look(cloud)
    assert [item["check"] for item in report.findings] == ["CREATOR-ACCESS"]
    assert report.notices == []


def test_single_people_on_shared_projects(cloud: Harness, assets: FakeAssets) -> None:
    assets.bind(PROJECT, "roles/viewer", "user:someone@example.com", "group:team@example.com")
    assert look(cloud).findings[0]["members"] == ["user:someone@example.com"]
    assert found(cloud) == [("DIRECT-ACCESS", PROJECT.removeprefix("//"))]
    # The customer decides about the projects that it asked for.
    ids = {"logs": "customer-a-logs-x1", "payments": "customer-a-netp-x1"}
    cloud.publish("projects", {"project_ids": ids, "project_numbers": {}})
    extra = {"display_name": "Payments", "folder": "production", "environment": "prod"}
    additional = {"payments": {**extra, "application": "payments"}}
    cloud.configure("projects", {"additional": additional})
    assert found(cloud) == []


def test_policy_below_the_organization(cloud: Harness, assets: FakeAssets) -> None:
    assets.policy("projects/4", "compute.requireOsLogin")
    assets.policy("folders/9", "iam.managed.disableServiceAccountKeyCreation")
    assets.policy("folders/9", "compute.someOtherConstraint")
    assert found(cloud) == [("POLICY-OVERRIDE", "projects/4"), ("POLICY-OVERRIDE", "folders/9")]
    allow(cloud, "compute.requireOsLogin", "projects/customer-a-netp-x1")
    assert found(cloud) == [("POLICY-OVERRIDE", "folders/9")]


def test_keys(cloud: Harness, assets: FakeAssets) -> None:
    assets.key("google@x", "SYSTEM_MANAGED")
    assets.key("person@x", "USER_MANAGED")
    assets.key("mystery@x", None)
    assert [resource.split("/")[4] for _, resource in found(cloud)] == ["person@x", "mystery@x"]


def test_projects(cloud: Harness, assets: FakeAssets) -> None:
    projects = assets.resources[f"{MANAGER}/Project"]
    projects[2]["labels"] = {**projects[2]["labels"], "owner": ""}
    assets.project("someones-project", "50", labels={})
    assets.project("sys-12345", "51")
    assets.project("old-project", "52", state="DELETE_REQUESTED")
    report = look(cloud)
    assert [(i["resource"], i["detail"]) for i in report.findings] == [
        ("projects/customer-a-logs-x1", "lacks owner")
    ]
    assert [item["resource"] for item in report.notices] == ["projects/someones-project"]


def test_missing_answers_are_never_clean(cloud: Harness, assets: FakeAssets) -> None:
    """An empty or partial inventory looks just like an organization without problems."""
    projects = assets.resources[f"{MANAGER}/Project"]
    removed = projects.pop()
    assert "customer-a-netp-x1" in look(cloud).problems[0]
    projects.append(removed)

    policies, assets.policies = assets.policies, []
    assert len(look(cloud).problems) == 4
    assets.policies = policies

    assets.resources.pop("orgpolicy.googleapis.com/Policy")
    assert len(look(cloud).problems) == 1
    del cloud.gcs.objects["customer-a-stat-x1-interfaces/org-policy/interface.json"]
    assert look(cloud).problems == [], "nothing to expect before the policies are deployed"


def test_one_failed_check_does_not_hide_the_others(cloud: Harness, assets: FakeAssets) -> None:
    assets.bind(BUCKET, "roles/storage.objectViewer", "allUsers")
    assets.fail = "ServiceAccountKey"
    report = look(cloud)
    assert report.problems == ["service account keys: GET searchAllResources failed: HTTP 400"]
    assert [item["check"] for item in report.findings] == ["PUBLIC-ACCESS"]
    assets.fail = None
    assets.policies.append({"resource": BUCKET, "assetType": "x"})
    assert len(look(cloud).problems) == 4


# The record, the summary and the issue


def results(h: Harness, **changes: dict[str, Any]) -> Path:
    folder = h.tmp / "results"
    folder.mkdir(exist_ok=True)
    for number, root in enumerate(roots_for(target(h).config)):
        result = {"root": root, "status": "CLEAN", "drifted": [], "pending": [], "policy": []}
        result |= changes.get(root, {})
        (folder / f"drift-{number}.json").write_text(json.dumps(result))
    return folder


CLEAN = Report([], [], [])
DRIFTED = {
    "status": "DRIFTED",
    "drifted": [{"address": 'a.b["```\n# x"]', "actions": ["update"]}],
}
EXPOSED = {
    "check": "PUBLIC-ACCESS",
    "resource": "b",
    "detail": "roles/viewer",
    "members": ["user:someone@example.com"],
}


def test_outcomes(cloud: Harness) -> None:
    t = target(cloud)

    def outcome(folder: Path, report: Report = CLEAN) -> Any:
        return scan.build(t, RUN, folder, report, NOW)["outcome"]

    assert outcome(results(cloud)) == "clean"
    pending = {"status": "PENDING", "pending": [{"address": "a.b", "actions": ["create"]}]}
    assert outcome(results(cloud, iam=pending)) == "clean"
    assert outcome(results(cloud, iam=DRIFTED)) == "findings"
    assert outcome(results(cloud), Report([EXPOSED], [], [])) == "findings"
    assert outcome(results(cloud), Report([], [EXPOSED], [])) == "clean"
    assert outcome(results(cloud), Report([EXPOSED], [], ["x"])) == "incomplete"
    assert outcome(results(cloud, iam={"status": "FAILED", "error": "why"})) == "incomplete"
    (results(cloud) / "drift-0.json").unlink()
    assert outcome(cloud.tmp / "results") == "incomplete", "a root without a result"
    assert outcome(cloud.tmp / "nothing") == "incomplete"


def test_summary_is_safe_and_names_nobody(cloud: Harness) -> None:
    t = target(cloud)
    record = scan.build(t, RUN, results(cloud, iam=DRIFTED), Report([EXPOSED], [], ["bad"]), NOW)
    text = scan.summary(t, record)
    assert "someone@example.com" not in text and "(1 members)" in text
    assert "\n# x" not in text
    assert text.count("```") == 6, "three closed blocks"
    many = Report([EXPOSED] * 5000, [], [])
    assert len(scan.summary(t, scan.build(t, RUN, results(cloud), many, NOW))) < 60_000


def test_stored_names_raise_every_alert_that_applies(cloud: Harness) -> None:
    t, storage = target(cloud), Storage(TOKEN, cloud.gcs.url, attempts=1)
    record = scan.build(t, RUN, results(cloud), Report([EXPOSED], [], ["bad"]), NOW)
    scan.store(t, storage, record)
    prefix = "customer-a-stat-x1-records/scans/gh-7"
    assert {key for key in cloud.gcs.objects if "/scans/" in key} == {
        f"{prefix}-findings.json",
        f"{prefix}-incomplete.json",
    }


class FakeIssues:
    def __init__(self) -> None:
        self.issues: list[dict[str, Any]] = [{"number": 1, "title": "Other", "state": "open"}]
        self.comments: list[int] = []

    def __call__(self, path: str, method: str = "GET", body: Any = None) -> Any:
        assert path.startswith("/repos/o/r/issues")
        if method == "GET":
            assert "creator=github-actions%5Bbot%5D" in path
            return [issue for issue in self.issues if issue["state"] == "open"]
        if method == "PATCH":
            self.issues[int(path.rsplit("/", 1)[1]) - 1] |= body
        elif path.endswith("/comments"):
            self.comments.append(int(path.split("/")[-2]))
        else:
            self.issues.append({"number": len(self.issues) + 1, "state": "open", **body})
        return {}


def test_one_issue_is_kept_and_closed() -> None:
    github = FakeIssues()
    for body in ("one", "two"):
        keep_issue(github, "o/r", scan.TITLE, body, done=None)
    assert [issue["title"] for issue in github.issues] == ["Other", scan.TITLE]
    assert github.issues[1]["body"] == "two"
    keep_issue(github, "o/r", scan.TITLE, "x", done="clean again")
    assert [issue["state"] for issue in github.issues] == ["open", "closed"]
    assert github.comments == [2]


@pytest.fixture
def job(cloud: Harness, monkeypatch: pytest.MonkeyPatch) -> Harness:
    """The environment of a GitHub job, with every address pointing at the fakes."""
    values = {
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_RUN_ID": "7",
        "GITHUB_SHA": "a" * 40,
        "GITHUB_ACTOR": "starter",
        "GITHUB_REPOSITORY": "o/r",
        "GITHUB_API_URL": "http://127.0.0.1:9",
        "GITHUB_TOKEN": TOKEN,
        "GITHUB_OUTPUT": str(cloud.tmp / "output"),
        "GITHUB_STEP_SUMMARY": str(cloud.tmp / "summary"),
        "GOOGLE_ACCESS_TOKEN": TOKEN,
        "FRAMEWORK_COMMIT": "f" * 40,
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    url = cloud.gcs.url
    monkeypatch.setattr("foundationctl.cli.Storage", lambda token: Storage(token, url, 1))
    made = lambda token, org: Inventory(token, org, f"{url}/assets", 1)  # noqa: E731
    monkeypatch.setattr("foundationctl.cli.Inventory", made)
    return cloud


def test_context_command(job: Harness) -> None:
    assert main(["scan", "context", str(job.repo)]) == 0
    outputs = dict(line.split("=", 1) for line in (job.tmp / "output").read_text().splitlines())
    assert outputs["account"].startswith("tf-verifier@")
    assert json.loads(outputs["roots"])[0] == "hierarchy"
    assert main(["scan", "context", str(job.repo), "networking/prod"]) == 0
    last = (job.tmp / "output").read_text().splitlines()[-1]
    assert last.startswith("account=tf-plan-networking@")
    assert main(["scan", "context", str(job.repo), "nonsense"]) == 1


def test_failed_drift_check_leaves_its_reason(job: Harness) -> None:
    job.gcs.objects["customer-a-stat-x1-state/iam/default.tfstate"] = (b'{"resources": [1]}', 1)
    path = job.tmp / "result.json"
    assert main(["scan", "drift", str(job.repo), "iam", str(path)]) == 1
    result = json.loads(path.read_text())
    assert result["status"] == "FAILED"
    assert "deploy these roots first" in result["error"]


def test_report_command_saves_the_record_even_if_github_fails(
    job: Harness, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = str(results(job))
    assert main(["scan", "report", str(job.repo), folder]) == 1
    assert "issues" in capsys.readouterr().err
    assert "customer-a-stat-x1-records/scans/gh-7-clean.json" in job.gcs.objects

    monkeypatch.setattr("foundationctl.cli.GitHub", lambda *_: FakeIssues())
    monkeypatch.setenv("GITHUB_RUN_ID", "8")
    assert main(["scan", "report", str(job.repo), folder]) == 0
    job.gcs.assets.bind(BUCKET, "roles/storage.objectViewer", "allUsers")
    monkeypatch.setenv("GITHUB_RUN_ID", "9")
    assert main(["scan", "report", str(job.repo), folder]) == 1
    record = job.gcs.json("customer-a-stat-x1-records/scans/gh-9-findings.json")
    assert record["findings"][0]["members"] == ["allUsers"]
    assert TOKEN not in json.dumps(record) + (job.tmp / "summary").read_text()


# The baseline


def test_no_pipeline_can_grant_a_privileged_role() -> None:
    lists = load_yaml(BASELINES / "grantable_roles.yaml")["grantable_roles"].values()
    privileged = set(load_yaml(BASELINES / "compliance.yaml")["privileged_roles"])
    assert not privileged & {role for roles in lists for role in roles}


def test_alerts_match_the_names_of_the_records() -> None:
    alerts = load_yaml(BASELINES / "alerts.yaml")["alerts"]
    name = "projects/_/buckets/c-stat-x-records/objects/scans/gh-7-{}.json"
    for outcome, expected in {
        "clean": {"scan-stopped"},
        "findings": {"scan-stopped", "scan-findings"},
        "incomplete": {"scan-stopped", "scan-incomplete"},
    }.items():
        matched = set()
        for key in ("scan-stopped", "scan-findings", "scan-incomplete"):
            text = alerts[key]["filter"].replace("{customer}", "c").replace("{suffix}", "x")
            pattern = re.search(r'resourceName=~"([^"]+)"', text)
            if pattern and re.search(pattern[1], name.format(outcome)):
                matched.add(key)
        assert matched == expected


def test_scan_workflow_cannot_change_anything() -> None:
    text = (FRAMEWORK_ROOT / ".github/workflows/reusable-scan.yml").read_text()
    jobs = yaml.safe_load(text)["jobs"]
    # Each drift job reaches only the read-only account of its own function.
    environments = {job.get("environment") for job in jobs.values()}
    assert environments == {None, "scan", "plan-${{ matrix.function }}"}
    assert "apply" not in "".join(line for line in text.splitlines() if "run:" in line)
    writes = {
        (name, key)
        for name, job in jobs.items()
        for key, value in job["permissions"].items()
        if value == "write"
    }
    assert writes == {("drift", "id-token"), ("report", "id-token"), ("report", "issues")}
