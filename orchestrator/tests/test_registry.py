"""Registration and the check of GitHub settings, against a local imitation of GitHub."""

import json
import re
import shutil
import subprocess
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from typing import Any

import pytest
import yaml
from fake_github import OWNER, FakeGitHub, Repo

from foundationctl.cli import main
from foundationctl.github import GitHub, GitHubError
from foundationctl.graph import graph_for
from foundationctl.loading import FRAMEWORK_ROOT, load_yaml
from foundationctl.register import (
    TEMPLATE,
    RegisterError,
    Registration,
    Request,
    _schedule,
    framework_commit,
)
from foundationctl.registry import change_issues, load_registry
from foundationctl.settings import Owner, Result, Settings, summary
from foundationctl.validation import validate_customer

EXAMPLE = FRAMEWORK_ROOT / "examples" / "customers" / "customer-a.yaml"
COMMIT = "c" * 40
NAME = "foundation-customer-a"


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub()


def register(github: FakeGitHub, config: Path = EXAMPLE) -> Registration:
    return Registration(github, Request(config, OWNER, ("help@example.com",), COMMIT), pause=0)


@pytest.fixture
def ready(github: FakeGitHub) -> FakeGitHub:
    done, result = register(github).run()
    assert len(done) == 4
    assert (result.findings, result.problems) == ([], [])
    return github


def entry(github: FakeGitHub) -> dict[str, Any]:
    files = github.repos["foundation-registry"].branches["register-customer-a"]
    data: dict[str, Any] = yaml.safe_load(files["customers/customer-a.yaml"])
    return data


def check(github: FakeGitHub) -> Result:
    return Settings(github, entry(github)).check()


# Registration


def test_dry_run_changes_nothing(github: FakeGitHub) -> None:
    assert register(github).prepare() is None
    assert github.writes == []


def test_registration(ready: FakeGitHub, tmp_path: Path) -> None:
    repo = ready.repos[NAME]
    files = repo.branches["main"]
    assert repo.data["visibility"] == "private"
    assert "pipeline.yaml" not in files, "a placeholder would point at another customer"
    assert files["customer.yaml"] == EXAMPLE.read_text()
    assert "exceptions.yaml" in files and ".github/CODEOWNERS" in files
    for text in files.values():
        assert "PLATFORM_GITHUB_ORG" not in text and "FRAMEWORK_COMMIT_SHA" not in text
    deploy = files[".github/workflows/deploy.yml"]
    assert f"{OWNER}/gcp-enterprise-foundation/.github/workflows/reusable-terraform" in deploy
    assert COMMIT in deploy
    pull = ready.repos["foundation-registry"].pulls[0]
    assert (pull["head"], pull["base"]) == ("register-customer-a", "main")
    assert ready.repos["foundation-registry"].branches["main"] == {}, "only a person may merge"
    (tmp_path / "customers").mkdir()
    (tmp_path / "customers/customer-a.yaml").write_text(yaml.safe_dump(entry(ready)))
    assert load_registry(tmp_path) == ({"customer-a": entry(ready)}, [])


def test_bootstrap_input_is_complete(ready: FakeGitHub) -> None:
    text = ready.repos[NAME].branches["main"]["bootstrap.tfvars"]
    given = dict(re.findall(r"^(\w+) += (.+)$", text, re.M))
    declared = re.findall(
        r'^variable "(\w+)"', (FRAMEWORK_ROOT / "bootstrap/variables.tf").read_text(), re.M
    )
    assert set(given) == set(declared)
    assert json.loads(given["github_repository_id"]) == str(ready.repos[NAME].data["id"])
    assert json.loads(given["github_owner_id"]) == "222"
    # Only this release's workflows are trusted, and state is kept in two regions.
    assert json.loads(given["framework_refs"]) == [COMMIT]
    assert json.loads(given["secondary_region"]) == "asia-south2"
    assert json.loads(given["lock_retention"]) is True
    assert "$" not in text and "%" not in text


def test_another_default_branch(github: FakeGitHub) -> None:
    github.default_branch = "master"
    _, result = register(github).run()
    assert result.findings == []
    assert "customer.yaml" in github.repos[NAME].branches["main"]
    assert github.repos[NAME].data["default_branch"] == "main"


@pytest.mark.parametrize(
    "step",
    ["git/trees", "git/refs", "PATCH /repos", "environments/apply-iam", "rulesets", "/pulls"],
)
def test_interrupted_run_is_finished_by_the_next(github: FakeGitHub, step: str) -> None:
    github.fail = step
    with pytest.raises(GitHubError):
        register(github).run()
    _, result = register(github).run()
    assert (result.findings, result.problems) == ([], [])
    assert len(github.repos["foundation-registry"].pulls) == 1
    assert len(github.repos[NAME].rulesets) == 1


def test_second_run_repairs_settings_only(ready: FakeGitHub) -> None:
    repo = ready.repos[NAME]
    repo.branches["main"]["customer.yaml"] += "# changed by the customer\n"
    before = dict(repo.branches["main"])
    repo.rulesets[0]["enforcement"] = "disabled"
    repo.policies["plan-iam"].append({"id": 9, "name": "*", "type": "branch"})
    assert len(check(ready).findings) == 2
    _, result = register(ready).run()
    assert result.findings == []
    assert repo.branches["main"] == before


Change = Callable[[FakeGitHub], Any]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda g: setattr(g, "compared", "diverged"), "not on the main branch"),
        (lambda g: setattr(g, "access", "none"), "use the framework's workflows"),
        (lambda g: g.team_ids.pop("security-reviewers"), "create the team security-reviewers"),
        (lambda g: g.repos.pop("foundation-registry"), "registry repository does not exist"),
        (lambda g: g.repos.update({NAME: Repo(NAME, 9, visibility="public")}), "not an active"),
        (lambda g: g.repos.update({NAME: Repo(NAME, 9, archived=True)}), "not an active"),
        (lambda g: g.repos.update({NAME: Repo("renamed", 9)}), "was renamed"),
    ],
)
def test_refusals_come_before_any_change(github: FakeGitHub, change: Change, message: str) -> None:
    change(github)
    with pytest.raises(RegisterError, match=message):
        register(github).run()
    assert github.writes == []


@pytest.mark.parametrize(
    ("files", "message"),
    [
        ({"README.md": "", "main.tf": ""}, "holds files"),
        ({"customer.yaml": "metadata: {customer_id: customer-b}"}, "belongs to another"),
        ({"customer.yaml": "- 1"}, "not valid YAML"),
    ],
)
def test_foreign_repository_is_left_alone(
    github: FakeGitHub, files: dict[str, str], message: str
) -> None:
    github.repos[NAME] = Repo(NAME, 9)
    github.repos[NAME].branches["main"] = files
    with pytest.raises(RegisterError, match=message):
        register(github).run()
    assert github.writes == []


def test_registry_entry_must_mean_the_same_repository(ready: FakeGitHub) -> None:
    registry = ready.repos["foundation-registry"]
    registry.branches["main"] = dict(registry.branches["register-customer-a"])
    done, _ = register(ready).run()
    assert not any("pull request" in line for line in done)
    ready.repos[NAME].data["id"] = 999
    with pytest.raises(RegisterError, match="another repository"):
        register(ready).run()


def test_customer_approval(github: FakeGitHub, tmp_path: Path) -> None:
    config = tmp_path / "customer.yaml"
    text = EXAMPLE.read_text()
    config.write_text(re.sub("(customer_approver_required:) false", r"\1 true", text))
    with pytest.raises(RegisterError, match="create the team customer-a-approvers"):
        register(github, config).prepare()
    github.team_ids["customer-a-approvers"] = 13
    _, result = register(github, config).run()
    assert result.findings == []
    assert github.repos[NAME].teams["customer-a-approvers"] == {"permission": "pull"}
    del github.repos[NAME].environments["customer-approval"]
    assert check(github).findings == ["environment customer-approval does not exist"]


def test_public_result_stops_registration(github: FakeGitHub) -> None:
    create = github._organization

    def public(path: str, method: str, body: Any) -> Any:
        made = create(path, method, body)
        if method == "POST":
            made["visibility"] = "public"
        return made

    github._organization = public  # type: ignore[method-assign]
    with pytest.raises(RegisterError, match="private"):
        register(github).run()
    assert "customer.yaml" not in github.repos[NAME].branches["main"]


def test_administrator_bypass_that_the_api_cannot_set_is_reported(github: FakeGitHub) -> None:
    github.knows_bypass = False
    _, result = register(github).run()
    assert len(result.findings) == 9
    assert all("can_admins_bypass is True" in text for text in result.findings)
    assert len(github.repos["foundation-registry"].pulls) == 1


def test_code_owner_errors_are_reported(ready: FakeGitHub) -> None:
    ready.repos[NAME].owner_errors = [{"line": 2, "kind": "Unknown owner"}]
    assert register(ready).run()[1].findings == ["CODEOWNERS line 2: Unknown owner"]


def test_schedules_are_spread() -> None:
    made = {_schedule(f"customer-{number}") for number in range(200)}
    assert len(made) > 150
    for text in made:
        found = re.fullmatch(r'"(\d+) (\d+),(\d+) \* \* \*"', text)
        assert found is not None
        minute, first, second = map(int, found.groups())
        assert 5 <= minute < 55 and 0 <= first < 12 and second == first + 12


def test_framework_commit_must_be_clean(tmp_path: Path) -> None:
    def git(*args: str) -> None:
        name = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "-C", str(tmp_path), *name, *args], check=True, capture_output=True)  # noqa: S603, S607

    git("init")
    with pytest.raises(RegisterError, match="no commit"):
        framework_commit(tmp_path)
    git("commit", "--allow-empty", "-m", "x")
    assert re.fullmatch("[0-9a-f]{40}", framework_commit(tmp_path))
    (tmp_path / "file").touch()
    with pytest.raises(RegisterError, match="uncommitted"):
        framework_commit(tmp_path)


# The daily check


def reviewers(repo: Repo) -> dict[str, Any]:
    rule: dict[str, Any] = repo.environments["apply-iam"]["protection_rules"][0]
    return rule


def rule(repo: Repo, kind: str) -> dict[str, Any]:
    rules: dict[str, Any] = {r["type"]: r.get("parameters") for r in repo.rulesets[0]["rules"]}
    found: dict[str, Any] = rules[kind]
    return found


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda r: r.data.update(visibility="public"), "visibility is public"),
        (lambda r: r.data.update(id=5), "repository.id is 5"),
        (lambda r: r.data["owner"].update(id=5), "owner.id is 5"),
        (lambda r: r.data.update(full_name="x/y"), "full_name is x/y"),
        (lambda r: r.actions.update(allowed_actions="all"), "allowed_actions is all"),
        (lambda r: r.actions.update(sha_pinning_required=False), "sha_pinning_required"),
        (lambda r: r.selected["patterns_allowed"].append("evil/*"), "evil"),
        (lambda r: r.token.update(default_workflow_permissions="write"), "is write"),
        (lambda r: r.environments.pop("apply-gke"), "apply-gke does not exist"),
        (lambda r: reviewers(r).update(prevent_self_review=False), "prevent_self_review is False"),
        (lambda r: reviewers(r)["reviewers"].clear(), "reviewers is []"),
        (
            lambda r: reviewers(r)["reviewers"].append(
                {"type": "User", "reviewer": {"login": "someone"}}
            ),
            "User someone",
        ),
        (lambda r: r.environments["apply-iam"]["protection_rules"].clear(), "has no reviewers"),
        (lambda r: r.environments["apply-iam"].update(can_admins_bypass=True), "can_admins_bypass"),
        (lambda r: r.environments["plan-iam"].update(deployment_branch_policy=None), "is None"),
        (lambda r: r.policies["plan-iam"].append({"id": 2, "name": "dev"}), "not only main"),
        (lambda r: r.policies["plan-iam"].clear(), "accepts []"),
        (lambda r: r.policies["plan-iam"][0].update(type="tag"), "not only main"),
        (lambda r: r.rulesets.clear(), "rules for main do not exist"),
        (lambda r: r.rulesets[0].update(enforcement="evaluate"), "enforcement is evaluate"),
        (lambda r: r.rulesets[0]["rules"].pop(0), "lack deletion"),
        (lambda r: r.rulesets[0]["bypass_actors"].append({"actor_id": 1}), "bypass_actors"),
        (lambda r: r.rulesets[0]["conditions"]["ref_name"]["exclude"].append("x"), "exclude"),
        (lambda r: rule(r, "pull_request").update(require_code_owner_review=False), "code_owner"),
        (
            lambda r: rule(r, "required_status_checks")["required_status_checks"].clear(),
            "required_status_checks is []",
        ),
        (lambda r: r.teams.update(extra={"permission": "admin"}), "team extra is admin"),
        (lambda r: r.teams.pop("security-reviewers"), "security-reviewers is no access"),
        (lambda r: r.people["outside"].append("guest"), "guest has access from outside"),
        (lambda r: r.keys.append({"title": "ci"}), "deploy key ci"),
        (lambda r: r.secrets.update({"actions/secrets": ["GCP_KEY"]}), "GCP_KEY"),
        (lambda r: r.secrets.update({"actions/organization-secrets": ["A"]}), "organization: A"),
        (
            lambda r: r.secrets.update({"environments/plan-iam/secrets": ["B"]}),
            "environment plan-iam: B",
        ),
        (
            lambda r: r.suites.append({"actor_name": "boss", "ref": "main", "pushed_at": "today"}),
            "boss bypassed",
        ),
    ],
)
def test_every_weaker_setting_is_found(
    ready: FakeGitHub, change: Callable[[Repo], Any], message: str
) -> None:
    change(ready.repos[NAME])
    result = check(ready)
    assert len(result.findings) == 1, result.findings
    assert message in result.findings[0]
    assert result.problems == []


def test_check_works_without_write_access(ready: FakeGitHub) -> None:
    ready.admin = False
    ready.calls.clear()
    result = check(ready)
    assert (result.findings, result.problems) == ([], [])
    assert any("bypass the rules for main is hidden" in text for text in result.notices)
    assert ready.writes == []


def test_hidden_settings_are_never_correct(ready: FakeGitHub) -> None:
    repo = ready.repos[NAME]
    del repo.environments["apply-iam"]["can_admins_bypass"]
    del repo.data["allow_forking"]
    repo.token = {}
    result = check(ready)
    assert result.findings == []
    assert len(result.problems) == 4
    ready.repos.clear()
    assert len(check_missing(ready)) == 6


def check_missing(github: FakeGitHub) -> list[str]:
    config = {"customer_id": "customer-a", "repository": f"{OWNER}/{NAME}", "repository_id": 1}
    return Settings(github, config | {"owner_id": 1, "customer_approval": False}).check().problems


def test_summary_cannot_be_formatted_from_outside() -> None:
    text = summary({"a": Result(findings=["```\n# x"], notices=["n"])}, ["other"])
    assert "\n# x" not in text and text.count("```") == 6
    assert "All settings match" in summary({"a": Result()}, [])


# The registry


@pytest.fixture
def folder(ready: FakeGitHub, tmp_path: Path) -> Path:
    (tmp_path / "customers").mkdir()
    write(tmp_path, entry(ready))
    return tmp_path


def write(folder: Path, data: dict[str, Any], name: str = "") -> None:
    path = folder / "customers" / f"{name or data['customer_id']}.yaml"
    path.write_text(yaml.safe_dump(data))


def test_registry_rules(folder: Path) -> None:
    good, issues = load_registry(folder)
    assert issues == []
    first = good["customer-a"]
    write(folder, first | {"customer_id": "customer-b"})
    write(folder, first | {"repository_id": 7, "repository": "o/r"}, "wrong-name")
    write(folder, first | {"secret": "x"}, "extra")
    (folder / "customers/notes.txt").touch()
    (folder / "customers/broken.yaml").write_text("[")
    found = "\n".join(map(str, load_registry(folder)[1]))
    for text in ("same repository as customer-a", "named after", "unknown field", "only <", "YAML"):
        assert text in found


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"state": "VALIDATED"}, None),
        ({"support_contacts": ["b@example.com"]}, None),
        ({"state": "ACTIVE"}, "cannot go from REGISTERED to ACTIVE"),
        ({"repository_id": 5}, "can never change"),
        ({"owner_id": 5}, "can never change"),
    ],
)
def test_registry_changes(folder: Path, change: dict[str, Any], message: str | None) -> None:
    before, _ = load_registry(folder)
    after = {"customer-a": before["customer-a"] | change}
    found = "\n".join(map(str, change_issues(before, after)))
    assert (message in found) if message else found == ""


def test_registry_entries_never_vanish_or_skip_ahead(folder: Path) -> None:
    before, _ = load_registry(folder)
    assert "kept forever" in str(change_issues(before, {})[0])
    ahead = {"customer-a": before["customer-a"] | {"state": "ACTIVE"}}
    assert "starts as REGISTERED" in str(change_issues({}, ahead)[0])


# Commands, templates and requests


@pytest.fixture
def shell(ready: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    monkeypatch.setenv("GH_TOKEN", "secret-token")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setattr("foundationctl.cli.GitHub", lambda *_: ready)
    monkeypatch.setattr("foundationctl.cli.framework_commit", lambda: COMMIT)
    return ready


def test_commands(shell: FakeGitHub, folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    command = ["customer", "register", str(EXAMPLE), "--owner", OWNER, "--contact", "h@example.com"]
    shell.calls.clear()
    assert main(command) == 0
    assert "would finish or repair" in capsys.readouterr().out
    assert shell.writes == []
    assert main(["registry", "validate", str(folder), "--previous", str(folder)]) == 0
    assert main(["registry", "check", str(folder)]) == 0
    assert main(["registry", "check", str(folder), "--customer", "nobody"]) == 1
    shell.repos[NAME].data["visibility"] = "public"
    assert main(["registry", "check", str(folder), "--customer", "customer-a"]) == 1
    data = load_registry(folder)[0]["customer-a"]
    write(folder, data | {"state": "DECOMMISSIONED"})
    assert main(["registry", "check", str(folder)]) == 0, "an archived customer is not checked"
    (folder / "customers/broken.yaml").write_text("[")
    assert main(["registry", "check", str(folder)]) == 1, "a broken entry is not skipped silently"


def test_registering_again_needs_the_same_contacts(shell: FakeGitHub) -> None:
    command = ["customer", "register", str(EXAMPLE), "--owner", OWNER, "--apply", "--contact"]
    assert main([*command, "help@example.com"]) == 0
    assert main([*command, "other@example.com"]) == 1


def test_scheduled_check_keeps_an_issue(
    shell: FakeGitHub, folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    issues: list[str | None] = []
    monkeypatch.setattr(
        "foundationctl.cli.keep_issue", lambda *_, done: issues.append(done and "closed")
    )
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    monkeypatch.setenv("GITHUB_TOKEN", "x")
    monkeypatch.setenv("GITHUB_API_URL", "x")
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    assert main(["registry", "check", str(folder)]) == 0
    shell.repos[NAME].keys.append({"title": "ci"})
    assert main(["registry", "check", str(folder)]) == 1
    assert issues == ["closed", None]
    assert "deploy key ci" in (tmp_path / "summary").read_text()


def test_new_repository_is_not_scanned_before_bootstrap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "repo"
    shutil.copytree(TEMPLATE, repo)
    (repo / "pipeline.yaml").unlink()
    for name, value in {
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_RUN_ID": "7",
        "GITHUB_SHA": COMMIT,
        "GITHUB_ACTOR": "a",
        "FRAMEWORK_COMMIT": COMMIT,
        "GITHUB_OUTPUT": str(tmp_path / "output"),
    }.items():
        monkeypatch.setenv(name, value)
    assert main(["scan", "context", str(repo)]) == 0
    assert (tmp_path / "output").read_text() == "roots=[]\ntargets=[]\n"
    assert main(["pipeline", "context", str(repo), "hierarchy"]) == 1


def test_baseline_covers_every_deployment_account() -> None:
    config, _ = validate_customer(load_yaml(EXAMPLE))
    assert config is not None
    functions = {stage.identity for stage in graph_for(config).stages.values() if stage.identity}
    functions -= {"verifier", "customer-admin"}
    wanted = load_yaml(FRAMEWORK_ROOT / "baselines/github.yaml")
    phases = {f"{phase}-{name}" for name in functions for phase in ("plan", "apply")}
    assert set(wanted["environments"]) == {"scan", *phases}
    owners = set(
        re.findall(r"@PLATFORM_GITHUB_ORG/(\S+)", (TEMPLATE / ".github/CODEOWNERS").read_text())
    )
    assert owners == set(wanted["teams"])


def test_every_action_in_use_is_allowed() -> None:
    allowed = load_yaml(FRAMEWORK_ROOT / "baselines/github.yaml")["selected_actions"]
    names = {pattern.split("@")[0] for pattern in allowed["patterns_allowed"]}
    files = [*TEMPLATE.rglob("*.yml"), *(FRAMEWORK_ROOT / ".github").rglob("reusable-*.yml")]
    files.append(FRAMEWORK_ROOT / ".github/actions/setup/action.yml")
    for path in files:
        for used in re.findall(r"uses: ([^@\s]+)@", path.read_text()):
            assert used in names or used.startswith(
                "PLATFORM_GITHUB_ORG/gcp-enterprise-foundation/"
            )


def test_requests() -> None:
    seen: list[str] = []
    answers = [(502, b""), (200, b'{"a": 1}'), (204, b""), (502, b""), (404, b""), (200, b"<")]

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            seen.append(self.command)
            code, body = answers[len(seen) - 1]
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_PUT = do_GET

        def log_message(self, *_: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        github = GitHub("secret-token", f"http://127.0.0.1:{server.server_port}")
        assert "secret-token" not in repr(github)
        assert github("/a") == {"a": 1}, "a read is repeated"
        assert github("/b", "PUT", {}) is None
        for path, method, text in (
            ("/c", "PUT", "502"),
            ("/d", "GET", "404"),
            ("/e", "GET", "JSON"),
        ):
            with pytest.raises(GitHubError, match=text):
                github(path, method)
        assert len(seen) == len(answers), "a change is never repeated"
    finally:
        server.shutdown()


# The organization and the framework repository


def check_owner(github: FakeGitHub) -> Result:
    return Owner(github, OWNER).check()


def test_organization_and_framework_match(github: FakeGitHub) -> None:
    github.members["foundation-reviewers"] = ["alice", "bob"]
    result = check_owner(github)
    assert (result.findings, result.problems) == ([], [])
    assert "members of foundation-reviewers: alice, bob" in result.notices


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda g: g.organization.update(default_repository_permission="read"), "is read"),
        (lambda g: g.organization.update(two_factor_requirement_enabled=False), "two_factor"),
        (lambda g: g.privacy.update({"security-reviewers": "closed"}), "privacy is closed"),
        (
            lambda g: g.repos["gcp-enterprise-foundation"].rulesets.pop(1),
            "release tag rules do not",
        ),
        (
            lambda g: (
                g.repos["gcp-enterprise-foundation"]
                .rulesets[0]["rules"][3]["parameters"]
                .update(required_approving_review_count=1)
            ),
            "required_approving_review_count is 1",
        ),
    ],
)
def test_weaker_organization_is_found(github: FakeGitHub, change: Change, message: str) -> None:
    change(github)
    result = check_owner(github)
    assert len(result.findings) == 1, result.findings
    assert message in result.findings[0]


def test_settings_only_owners_can_read_are_unknown(github: FakeGitHub) -> None:
    del github.organization["default_repository_permission"]
    result = check_owner(github)
    assert result.problems == ["organization.default_repository_permission is not shown by GitHub"]


def test_customer_team_is_made_secret(github: FakeGitHub, tmp_path: Path) -> None:
    github.team_ids["customer-a-approvers"] = 13
    github.privacy["customer-a-approvers"] = "closed"
    document = load_yaml(EXAMPLE)
    document["spec"]["approvals"] = {"customer_approver_required": True}
    config = tmp_path / "customer.yaml"
    config.write_text(yaml.safe_dump(document))
    _, result = register(github, config).run()
    assert (result.findings, result.problems) == ([], [])
    assert github.privacy["customer-a-approvers"] == "secret"
