"""Registers a customer: a private repository, its settings, and a pull request to the registry.

Without --apply it only reads and says what it would do. Every step may be repeated, so a run
that stopped part way is finished by running it again. Nothing is ever deleted or overwritten.
"""

import base64
import hashlib
import json
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from foundationctl import __version__
from foundationctl.github import Call, find
from foundationctl.loading import FRAMEWORK_ROOT, load_yaml, schema_issues
from foundationctl.models import CustomerFoundation
from foundationctl.registry import Entry
from foundationctl.settings import Result, Settings, baseline
from foundationctl.validation import validate_customer

TEMPLATE = FRAMEWORK_ROOT / "templates" / "customer-repo"
CRON = '"23 1,13 * * *"'


class RegisterError(Exception):
    """Registration must stop. The message says what to do."""


def framework_commit(folder: Path = FRAMEWORK_ROOT) -> str:
    """The commit of this checkout, which must be exactly what the customer will run."""

    def git(*args: str) -> str:
        done = subprocess.run(  # noqa: S603 - fixed arguments
            ["git", "-C", str(folder), *args],  # noqa: S607
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode:
            raise RegisterError("this framework copy has no commit to register")
        return done.stdout.strip()

    commit = git("rev-parse", "HEAD")
    if git("status", "--porcelain"):
        raise RegisterError("this framework copy has uncommitted changes; use a clean release")
    return commit


@dataclass(frozen=True)
class Request:
    customer_file: Path
    owner: str
    contacts: tuple[str, ...]
    commit: str


def _schedule(customer_id: str) -> str:
    """A time of its own for each customer, twice a day, away from GitHub's busy full hours."""
    number = int.from_bytes(hashlib.sha256(customer_id.encode()).digest()[:4])
    hour = number // 50 % 12
    return f'"{number % 50 + 5} {hour},{hour + 12} * * *"'


def _second_region(config: CustomerFoundation) -> str:
    """State is kept in two regions of one continent: the first allowed one after the primary."""
    primary = config.spec.regions.primary
    continent = primary.split("-")[0]
    for region in config.spec.regions.allowed:
        if region != primary and region.split("-")[0] == continent:
            return region
    raise RegisterError(
        f"regions.allowed needs a second region on the same continent as {primary}, "
        "so that deployment state survives the loss of one region"
    )


def _bootstrap_input(config: CustomerFoundation, entry: Entry, framework: str, commit: str) -> str:
    projects = config.spec.projects
    values = {
        "customer_id": config.metadata.customer_id,
        "organization_id": config.spec.organization.organization_id,
        "billing_account_id": config.spec.organization.billing_account_id,
        "region": config.spec.regions.primary,
        "project_suffix": projects.id_suffix,
        "cost_center": projects.cost_center,
        "owner": projects.owner,
        "github_repository_id": str(entry["repository_id"]),
        "github_owner_id": str(entry["owner_id"]),
        "framework_repository": framework,
        # Only this release's workflows are trusted. An upgrade adds the next release here.
        "framework_refs": [commit],
        "secondary_region": _second_region(config),
        # The same choice the customer made for audit logs: production locks, tests do not.
        "lock_retention": config.spec.audit_logs.lock_retention,
    }
    lines = [f"{name:<20} = {json.dumps(value)}" for name, value in values.items()]
    head = "# Input for the framework's bootstrap, written at registration. It holds no secrets."
    return "\n".join([head, *lines, ""])


def render(request: Request, config: CustomerFoundation, entry: Entry) -> dict[str, str]:
    """The first content of the customer repository, by path."""
    customer = config.metadata.customer_id
    names = baseline(request.owner)
    files = {}
    for path in sorted(TEMPLATE.rglob("*")):
        name = path.relative_to(TEMPLATE).as_posix()
        # Bootstrap produces pipeline.yaml. Until then the workflows must find none.
        if path.is_file() and name not in {"customer.yaml", "pipeline.yaml", ".DS_Store"}:
            text = path.read_text(encoding="utf-8")
            text = text.replace("PLATFORM_GITHUB_ORG", request.owner)
            files[name] = text.replace("FRAMEWORK_COMMIT_SHA", request.commit)
    scan = ".github/workflows/scan.yml"
    if files[scan].count(CRON) != 1:
        raise RegisterError("the scan workflow in the template has no known schedule")
    files[scan] = files[scan].replace(CRON, _schedule(customer))
    files["customer.yaml"] = request.customer_file.read_text(encoding="utf-8")
    framework = f"{request.owner}/{names['framework']}"
    files["bootstrap.tfvars"] = _bootstrap_input(config, entry, framework, request.commit)
    return files


class Registration:
    def __init__(self, github: Call, request: Request, pause: float = 2) -> None:
        self.github, self.request, self.pause = github, request, pause
        config, issues = validate_customer(load_yaml(request.customer_file))
        if issues or config is None:
            raise RegisterError("invalid configuration:\n" + "\n".join(map(str, issues)))
        self.config = config
        self.customer = config.metadata.customer_id
        names = baseline(request.owner)
        self.framework = f"/repos/{request.owner}/{names['framework']}"
        self.registry = f"/repos/{request.owner}/{names['registry']}"
        self.name = f"{names['repository_prefix']}{self.customer}"
        self.path = f"/repos/{request.owner}/{self.name}"
        self.file = f"customers/{self.customer}.yaml"

    # Everything below only reads

    def prepare(self) -> dict[str, Any] | None:
        """Check what must already exist. Returns the repository, or None if it is new."""
        if self.name in {self.framework.rpartition("/")[2], self.registry.rpartition("/")[2]}:
            raise RegisterError(f"the name {self.name} is taken by the platform itself")
        self._framework()
        settings = Settings(self.github, self._entry({"id": 1, "owner": {"id": 1}}))
        for team in settings.teams:
            if find(self.github, f"/orgs/{self.request.owner}/teams/{team}") is None:
                raise RegisterError(f"create the team {team} in {self.request.owner} first")
        if find(self.github, self.registry) is None:
            raise RegisterError("the registry repository does not exist, or you cannot see it")
        repository: dict[str, Any] | None = find(self.github, self.path)
        if repository is not None:
            if repository["full_name"] != f"{self.request.owner}/{self.name}":
                raise RegisterError(f"{self.name} was renamed; settle that first")
            if repository["visibility"] != "private" or repository["archived"]:
                raise RegisterError(f"{self.name} exists but is not an active private repository")
            self._content(repository)
        self._registered(repository)
        return repository

    def _framework(self) -> None:
        commit = self.request.commit
        # The customer's workflows run this commit, so it must have passed review.
        compared = find(self.github, f"{self.framework}/compare/{commit}...main")
        if compared is None or compared["status"] not in {"ahead", "identical"}:
            raise RegisterError(f"framework commit {commit} is not on the main branch at GitHub")
        access = self.github(f"{self.framework}/actions/permissions/access")
        if access["access_level"] not in {"organization", "enterprise"}:
            raise RegisterError("let other repositories use the framework's workflows first")

    def _entry(self, repository: dict[str, Any]) -> Entry:
        entry = {
            "schema_version": "1.0",
            "customer_id": self.customer,
            "repository": f"{self.request.owner}/{self.name}",
            "repository_id": repository["id"],
            "owner_id": repository["owner"]["id"],
            "framework_version": __version__,
            "state": "REGISTERED",
            "customer_approval": self.config.spec.approvals.customer_approver_required,
            "support_contacts": list(self.request.contacts),
        }
        if found := schema_issues("registry", entry):
            raise RegisterError("invalid registry entry:\n" + "\n".join(map(str, found)))
        return entry

    def _read(self, repository: str, path: str, ref: str) -> str | None:
        found = find(self.github, f"{repository}/contents/{path}?ref={ref}")
        return None if found is None else base64.b64decode(found["content"]).decode()

    def _content(self, repository: dict[str, Any]) -> bool:
        """Whether the repository has its content already. Refuses one that is not ours."""
        text = self._read(self.path, "customer.yaml", "main")
        if text is None:
            listed = find(self.github, f"{self.path}/contents/?ref={repository['default_branch']}")
            if {item["name"] for item in listed or []} - {"README.md"}:
                raise RegisterError(f"{self.name} holds files that registration did not write")
            return False
        if _parse(text).get("metadata", {}).get("customer_id") != self.customer:
            raise RegisterError(f"{self.name} belongs to another customer")
        return True

    def _registered(self, repository: dict[str, Any] | None) -> bool:
        """Whether the registry has this customer. Its ID must still mean the same repository."""
        text = self._read(self.registry, self.file, "main")
        if text is None:
            return False
        known = _parse(text)
        if repository is None or repository["id"] != known.get("repository_id"):
            raise RegisterError(f"the registry has {self.customer} with another repository")
        if known.get("customer_approval") != self._entry(repository)["customer_approval"]:
            raise RegisterError("change customer_approval in the registry first")
        return True

    # Everything below changes GitHub

    def run(self) -> tuple[list[str], Result]:
        """Do whatever is missing. Returns what was done and how the settings compare."""
        done: list[str] = []
        repository = self.prepare()
        if repository is None:
            body = {
                "name": self.name,
                "description": f"GCP foundation of {self.customer}",
                "visibility": "private",
                "private": True,
                "has_wiki": False,
                "has_projects": False,
                "auto_init": True,  # GitHub's file calls need a first commit
            }
            repository = self.github(f"/orgs/{self.request.owner}/repos", "POST", body)
            if repository["visibility"] != "private":
                raise RegisterError(f"GitHub did not make {self.name} private; delete it")
            done.append(f"created the private repository {repository['full_name']}")
        entry = self._entry(repository)
        if not self._content(repository):
            self._first_commit(repository, render(self.request, self.config, entry))
            done.append("added the first content")
        settings = Settings(self.github, entry)
        settings.apply()
        done.append("applied the settings")
        if not self._registered(repository):
            done.append(f"registry pull request: {self._pull_request(entry)}")
        errors = self.github(f"{self.path}/codeowners/errors")["errors"]
        result = Settings(self.github, entry).check()
        result.findings += [f"CODEOWNERS line {e['line']}: {e['kind']}" for e in errors]
        return done, result

    def _first_commit(self, repository: dict[str, Any], files: dict[str, str]) -> None:
        refs, branch = f"{self.path}/git", repository["default_branch"]
        for _ in range(5):  # a new repository can take a moment
            if head := find(self.github, f"{refs}/ref/heads/{branch}"):
                break
            time.sleep(self.pause)
        else:
            raise RegisterError("GitHub has not finished creating the repository; run this again")
        tree = [
            {"path": path, "mode": "100644", "type": "blob", "content": text}
            for path, text in files.items()
        ]
        made = self.github(f"{refs}/trees", "POST", {"tree": tree})
        body = {
            "message": f"Register {self.customer}",
            "tree": made["sha"],
            "parents": [head["object"]["sha"]],
        }
        commit = self.github(f"{refs}/commits", "POST", body)["sha"]
        if branch == "main":
            self.github(f"{refs}/refs/heads/main", "PATCH", {"sha": commit})
        else:
            self.github(f"{refs}/refs", "POST", {"ref": "refs/heads/main", "sha": commit})
            self.github(self.path, "PATCH", {"default_branch": "main"})

    def _pull_request(self, entry: Entry) -> str:
        branch, text = f"register-{self.customer}", yaml.safe_dump(entry, sort_keys=False)
        refs = f"{self.registry}/git"
        if find(self.github, f"{refs}/ref/heads/{branch}") is None:
            head = self.github(f"{refs}/ref/heads/main")["object"]["sha"]
            self.github(f"{refs}/refs", "POST", {"ref": f"refs/heads/{branch}", "sha": head})
        waiting = self._read(self.registry, self.file, branch)
        if waiting is None:
            body = {
                "message": f"Register {self.customer}",
                "content": base64.b64encode(text.encode()).decode(),
                "branch": branch,
            }
            self.github(f"{self.registry}/contents/{self.file}", "PUT", body)
        elif _parse(waiting) != entry:
            raise RegisterError(f"branch {branch} of the registry holds another entry; delete it")
        query = f"state=open&head={self.request.owner}:{branch}"
        for pull in self.github(f"{self.registry}/pulls?{query}"):
            return str(pull["html_url"])
        body = {
            "title": f"Register {self.customer}",
            "head": branch,
            "base": "main",
            "body": f"Repository: {entry['repository']} ({entry['repository_id']})",
        }
        return str(self.github(f"{self.registry}/pulls", "POST", body)["html_url"])


def _parse(text: str) -> dict[str, Any]:
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        data = None
    if not isinstance(data, dict):
        raise RegisterError("a file at GitHub is not valid YAML")
    return data
