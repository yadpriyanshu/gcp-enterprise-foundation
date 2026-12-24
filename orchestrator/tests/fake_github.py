"""Minimal local GitHub organization. It keeps settings, and refuses what it does not know."""

import base64
import copy
import re
from typing import Any

from foundationctl.github import GitHubError
from foundationctl.loading import FRAMEWORK_ROOT, load_yaml

OWNER = "example-org"
BRANCH_POLICIES = {"protected_branches": False, "custom_branch_policies": True}


class Repo:
    def __init__(self, name: str, number: int, **changes: Any) -> None:
        self.data: dict[str, Any] = {
            "id": number,
            "name": name,
            "full_name": f"{OWNER}/{name}",
            "owner": {"id": 222, "login": OWNER},
            "visibility": "private",
            "archived": False,
            "default_branch": "main",
            "has_issues": True,
            "allow_forking": True,
            **changes,
        }
        self.actions: dict[str, Any] = {"enabled": True, "allowed_actions": "all"}
        self.actions["sha_pinning_required"] = False
        self.selected: dict[str, Any] = {}
        self.token = {"default_workflow_permissions": "write"}
        self.token["can_approve_pull_request_reviews"] = True  # type: ignore[assignment]
        self.environments: dict[str, dict[str, Any]] = {}
        self.policies: dict[str, list[dict[str, Any]]] = {}
        self.secrets: dict[str, list[str]] = {}
        self.rulesets: list[dict[str, Any]] = []
        self.suites: list[dict[str, Any]] = []
        self.teams: dict[str, dict[str, Any]] = {}
        self.people: dict[str, list[str]] = {"outside": [], "direct": ["operator"]}
        self.keys: list[dict[str, Any]] = []
        self.branches: dict[str, dict[str, str]] = {}
        self.pulls: list[dict[str, Any]] = []
        self.owner_errors: list[dict[str, Any]] = []


class FakeGitHub:
    def __init__(self) -> None:
        self.repos = {
            "gcp-enterprise-foundation": Repo("gcp-enterprise-foundation", 1),
            "foundation-registry": Repo("foundation-registry", 2),
        }
        self.repos["foundation-registry"].branches["main"] = {}
        # The framework repository is protected as its baseline asks.
        wanted = load_yaml(FRAMEWORK_ROOT / "baselines" / "github.yaml")
        framework = self.repos["gcp-enterprise-foundation"]
        for number, name in enumerate(("framework_ruleset", "framework_tags"), 1):
            framework.rulesets.append({"id": number, **copy.deepcopy(wanted[name])})
        self.access = "organization"
        self.compared = "ahead"
        self.knows_bypass = True
        self.team_ids = {"foundation-reviewers": 11, "security-reviewers": 12}
        self.privacy: dict[str, str] = {}
        self.organization = {
            "login": OWNER,
            "default_repository_permission": "none",
            "members_can_create_public_repositories": False,
            "members_can_fork_private_repositories": False,
            "web_commit_signoff_required": True,
            "two_factor_requirement_enabled": True,
        }
        self.members: dict[str, list[str]] = {}
        self.default_branch = "main"
        self.admin = True  # may see and change everything
        self.calls: list[tuple[str, str, Any]] = []
        self.fail: str | None = None  # the first call that contains this text fails once
        self.trees: dict[str, dict[str, str]] = {}

    @property
    def writes(self) -> list[str]:
        return [f"{method} {path}" for method, path, _ in self.calls if method != "GET"]

    def __call__(self, path: str, method: str = "GET", body: Any = None) -> Any:
        self.calls.append((method, path, copy.deepcopy(body)))
        if self.fail and self.fail in f"{method} {path}":
            self.fail = None
            raise GitHubError(f"{method} {path} failed: HTTP 502", 502)
        if method != "GET" and not self.admin:
            raise GitHubError("forbidden", 403)
        path, _, query = path.partition("?")
        if found := re.fullmatch(rf"/orgs/{OWNER}(?:/(.+))?", path):
            return copy.deepcopy(self._organization(found[1] or "", method, body))
        found = re.fullmatch(rf"/repos/{OWNER}/([^/]+)/?(.*)", path)
        if not found or found[1] not in self.repos:
            raise GitHubError("not found", 404)
        return copy.deepcopy(self._repo(self.repos[found[1]], found[2], method, body, query))

    def _organization(self, path: str, method: str, body: Any) -> Any:
        if not path:
            return self.organization
        if (method, path) == ("POST", "repos"):
            repo = Repo(body["name"], 100 + len(self.repos), default_branch=self.default_branch)
            repo.branches[self.default_branch] = {"README.md": ""}
            self.repos[body["name"]] = repo
            return repo.data
        _, team, *rest = path.split("/")
        if team not in self.team_ids:
            raise GitHubError("not found", 404)
        if rest == ["members"]:
            return [{"login": login} for login in self.members.get(team, [])]
        if rest:
            self.repos[rest[2]].teams[team] = {"permission": body["permission"]}
            return None
        if method == "PATCH":
            self.privacy[team] = body["privacy"]
        return {
            "id": self.team_ids[team],
            "slug": team,
            "privacy": self.privacy.get(team, "secret"),
        }

    def _repo(self, repo: Repo, path: str, method: str, body: Any, query: str) -> Any:
        if not path:
            if method == "PATCH":
                repo.data |= body
            return repo.data
        area = path.split("/")[0]
        handler = getattr(self, f"_{area}", None)
        if handler is None:
            raise AssertionError(f"unknown call: {method} {path}")
        return handler(repo, path, method, body, query)

    def _compare(self, repo: Repo, path: str, *_: Any) -> Any:
        return {"status": self.compared}

    def _codeowners(self, repo: Repo, *_: Any) -> Any:
        return {"errors": repo.owner_errors}

    def _actions(self, repo: Repo, path: str, method: str, body: Any, _: str) -> Any:
        if path.endswith("secrets"):
            return self._listed(repo, path)
        if path.endswith("/access"):
            return {"access_level": self.access}
        name = {"selected-actions": "selected", "workflow": "token"}.get(
            path.rsplit("/", 1)[1], "actions"
        )
        if method == "PUT":
            setattr(repo, name, body)
            return None
        return getattr(repo, name)

    def _listed(self, repo: Repo, path: str) -> Any:
        names = repo.secrets.get(path, [])
        return {"total_count": len(names), "secrets": [{"name": name} for name in names]}

    def _dependabot(self, repo: Repo, path: str, *_: Any) -> Any:
        return self._listed(repo, path)

    def _environments(self, repo: Repo, path: str, method: str, body: Any, _: str) -> Any:
        _, *rest = path.split("/")
        if not rest:
            return {"environments": list(repo.environments.values())}
        name, *rest = rest
        if rest and rest[0] == "secrets":
            return self._listed(repo, path)
        if rest:
            policies = repo.policies[name]
            if method == "POST":
                policies.append({"id": len(policies) + 1, **body})
            if method == "DELETE":
                policies[:] = [p for p in policies if str(p["id"]) != rest[1]]
            return {"branch_policies": policies}
        if "can_admins_bypass" in body and not self.knows_bypass:
            raise GitHubError("unknown field", 422)
        rules = []
        if body.get("reviewers"):
            slugs = {number: slug for slug, number in self.team_ids.items()}
            who = [
                {"type": r["type"], "reviewer": {"id": r["id"], "slug": slugs[r["id"]]}}
                for r in body["reviewers"]
            ]
            rule = {"type": "required_reviewers", "reviewers": who}
            rules.append(rule | {"prevent_self_review": body["prevent_self_review"]})
        repo.policies.setdefault(name, [])
        repo.environments[name] = {
            "name": name,
            "protection_rules": rules,
            "deployment_branch_policy": body["deployment_branch_policy"],
            "can_admins_bypass": body.get("can_admins_bypass", True),
        }
        return repo.environments[name]

    def _rulesets(self, repo: Repo, path: str, method: str, body: Any, query: str) -> Any:
        _, *rest = path.split("/")
        if rest == ["rule-suites"]:
            assert "rule_suite_result=bypass" in query
            return repo.suites
        if method == "POST":
            repo.rulesets.append({"id": len(repo.rulesets) + 1, **body})
        if not rest:
            return [{"id": item["id"], "name": item["name"]} for item in repo.rulesets]
        shown = next(item for item in repo.rulesets if str(item["id"]) == rest[0])
        if method == "PUT":
            shown |= body
        hidden = set() if self.admin else {"bypass_actors"}
        return {key: value for key, value in shown.items() if key not in hidden}

    def _teams(self, repo: Repo, *_: Any) -> Any:
        return [{"slug": slug, **team} for slug, team in repo.teams.items()]

    def _collaborators(self, repo: Repo, path: str, method: str, body: Any, query: str) -> Any:
        kind = "outside" if "affiliation=outside" in query else "direct"
        return [{"login": login} for login in repo.people[kind]]

    def _keys(self, repo: Repo, *_: Any) -> Any:
        return repo.keys

    def _contents(self, repo: Repo, path: str, method: str, body: Any, query: str) -> Any:
        name = path.removeprefix("contents").strip("/")
        if method == "PUT":
            files = repo.branches[body["branch"]]
            assert name not in files, "a changed file needs its old SHA"
            files[name] = base64.b64decode(body["content"]).decode()
            return {}
        files = repo.branches.get(query.removeprefix("ref="), {})
        if not name and files:
            return [{"name": top} for top in {file.split("/")[0] for file in files}]
        if name not in files:
            raise GitHubError("not found", 404)
        return {"content": base64.encodebytes(files[name].encode()).decode()}

    def _git(self, repo: Repo, path: str, method: str, body: Any, _: str) -> Any:
        if path == "git/trees":
            sha = f"tree{len(self.trees)}"
            self.trees[sha] = {item["path"]: item["content"] for item in body["tree"]}
            return {"sha": sha}
        if path == "git/commits":
            assert body["parents"]
            return {"sha": body["tree"]}
        branch = (body or {}).get("ref", path).rpartition("heads/")[2]
        if method == "GET":
            if branch not in repo.branches:
                raise GitHubError("not found", 404)
            return {"object": {"sha": f"head-{branch}"}}
        source = body["sha"].removeprefix("head-")
        repo.branches[branch] = dict(self.trees.get(source) or repo.branches.get(source, {}))
        return {}

    def _pulls(self, repo: Repo, path: str, method: str, body: Any, query: str) -> Any:
        if method == "GET":
            head = query.rpartition(":")[2]
            return [pull for pull in repo.pulls if pull["head"] == head]
        repo.pulls.append({**body, "html_url": f"https://example.test/{len(repo.pulls) + 1}"})
        return repo.pulls[-1]
