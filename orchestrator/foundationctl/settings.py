"""GitHub settings of a customer repository: applied at registration, compared every day.

They decide who may approve and what may run, but they are not files, so no pull request
shows a change. What GitHub does not show counts as unknown, never as correct.
"""

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

from foundationctl.approval import CUSTOMER_ENVIRONMENT
from foundationctl.github import Call, GitHubError, code_block
from foundationctl.loading import FRAMEWORK_ROOT, load_yaml
from foundationctl.registry import Entry

TITLE = "GitHub settings of customer repositories need attention"
BRANCHES = {"protected_branches": False, "custom_branch_policies": True}


@dataclass
class Result:
    findings: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def baseline(owner: str) -> dict[str, Any]:
    wanted = load_yaml(FRAMEWORK_ROOT / "baselines" / "github.yaml")
    chosen = wanted["selected_actions"]
    chosen["patterns_allowed"] = [p.replace("{owner}", owner) for p in chosen["patterns_allowed"]]
    return wanted


def _by_type(rules: list[dict[str, Any]]) -> dict[str, Any]:
    return {rule["type"]: rule.get("parameters") or {} for rule in rules}


class _Comparing:
    result: Result

    def _compare(self, name: str, wanted: Any, shown: Any) -> None:
        if isinstance(wanted, dict) and isinstance(shown, dict):
            for key, value in wanted.items():
                if key in shown:
                    self._compare(f"{name}.{key}", value, shown[key])
                else:
                    self.result.problems.append(f"{name}.{key} is not shown by GitHub")
            return
        if isinstance(wanted, list) and isinstance(shown, list):
            if wanted and isinstance(wanted[0], dict) and len(wanted) == len(shown):
                for item, other in zip(wanted, shown, strict=True):
                    self._compare(name, item, other)
                return
            wanted, shown = (sorted(map(str, items)) for items in (wanted, shown))
        if wanted != shown:
            self.result.findings.append(f"{name} is {shown}, not {wanted}")

    def _ruleset(self, github: Call, path: str, wanted: dict[str, Any], what: str) -> None:
        """Compare one ruleset of a repository with the baseline."""
        found = github(f"{path}/rulesets?includes_parents=false&per_page=100")
        number = next((int(i["id"]) for i in found if i["name"] == wanted["name"]), None)
        if number is None:
            self.result.findings.append(f"{what} do not exist")
            return
        wanted = dict(wanted)
        shown = github(f"{path}/rulesets/{number}")
        wanted["rules"], shown["rules"] = _by_type(wanted["rules"]), _by_type(shown["rules"])
        for kind in wanted["rules"].keys() - shown["rules"].keys():
            self.result.findings.append(f"{what} lack {kind}")
            del wanted["rules"][kind]
        if "bypass_actors" not in shown:
            # Hidden from everyone who cannot change the rules. The rule history still shows
            # each time somebody used such a permission.
            del wanted["bypass_actors"]
            self.result.notices.append(f"who may bypass {what} is hidden from this check")
        self._compare(what, wanted, shown)


class Owner(_Comparing):
    """The GitHub organization and the framework repository that every customer depends on.

    A person who can change the framework's workflows, or who joins a reviewing team, reaches
    every customer, so these are compared each day like a customer repository.
    """

    def __init__(self, github: Call, owner: str) -> None:
        self.github, self.owner = github, owner
        self.wanted = baseline(owner)
        self.result = Result()

    def check(self) -> Result:
        for name, compare in {
            "organization": self._organization,
            "teams": self._teams,
            "framework branch rules": self._framework_branches,
            "framework release rules": self._framework_releases,
        }.items():
            try:
                compare()
            except GitHubError as error:
                self.result.problems.append(f"{name}: {error}")
            except (KeyError, TypeError, AttributeError, ValueError):
                self.result.problems.append(f"{name}: GitHub returned an unexpected answer")
        return self.result

    @property
    def _framework(self) -> str:
        return f"/repos/{self.owner}/{self.wanted['framework']}"

    def _framework_branches(self) -> None:
        wanted = self.wanted["framework_ruleset"]
        self._ruleset(self.github, self._framework, wanted, "the framework's rules")

    def _framework_releases(self) -> None:
        wanted = self.wanted["framework_tags"]
        self._ruleset(self.github, self._framework, wanted, "the release tag rules")

    def _organization(self) -> None:
        # Fields that only owners can read are missing for others, which reports them as
        # unknown rather than correct.
        self._compare(
            "organization", self.wanted["organization"], self.github(f"/orgs/{self.owner}")
        )

    def _teams(self) -> None:
        for team in self.wanted["teams"]:
            shown = self.github(f"/orgs/{self.owner}/teams/{team}")
            self._compare(f"team {team}.privacy", self.wanted["team_privacy"], shown["privacy"])
            members = self.github(f"/orgs/{self.owner}/teams/{team}/members?per_page=100")
            people = sorted(person["login"] for person in members)
            self.result.notices.append(f"members of {team}: {', '.join(people) or 'none'}")


class Settings(_Comparing):
    """The wanted settings of one repository, and the calls that set or compare them."""

    def __init__(self, github: Call, entry: Entry) -> None:
        self.github, self.entry = github, entry
        self.owner = entry["repository"].partition("/")[0]
        self.path = f"/repos/{entry['repository']}"
        self.wanted = baseline(self.owner)
        self.teams: dict[str, str] = dict(self.wanted["teams"])
        self.environments: dict[str, str | None] = dict(self.wanted["environments"])
        if entry["customer_approval"]:
            team = f"{entry['customer_id']}-approvers"
            self.teams[team] = self.wanted["customer_team_role"]
            self.environments[CUSTOMER_ENVIRONMENT] = team
        self.result = Result()

    # Setting

    def apply(self) -> None:
        """Set everything. Safe to repeat. Secrets, keys and people are never removed."""
        wanted, github = self.wanted, self.github
        ids = {}
        for team, role in self.teams.items():
            shown = github(f"/orgs/{self.owner}/teams/{team}")
            ids[team] = shown["id"]
            if shown.get("privacy") != wanted["team_privacy"]:
                github(
                    f"/orgs/{self.owner}/teams/{team}", "PATCH", {"privacy": wanted["team_privacy"]}
                )
            github(f"/orgs/{self.owner}/teams/{team}{self.path}", "PUT", {"permission": role})
        actions = f"{self.path}/actions/permissions"
        self._set(self.path, "PATCH", wanted["repository"])
        self._set(actions, "PUT", wanted["actions"], whole=True)
        github(f"{actions}/selected-actions", "PUT", wanted["selected_actions"])
        github(f"{actions}/workflow", "PUT", wanted["workflow_token"])
        for name, reviewers in self.environments.items():
            body: dict[str, Any] = {"deployment_branch_policy": BRANCHES}
            if reviewers:
                body["reviewers"] = [{"type": "Team", "id": ids[reviewers]}]
                body["prevent_self_review"] = True
            path = f"{self.path}/environments/{name}"
            self._environment(path, body)
            self._only_main(f"{path}/deployment-branch-policies")
        rulesets = f"{self.path}/rulesets"
        number = self._ruleset_id()
        if number is None:
            github(rulesets, "POST", wanted["ruleset"])
        else:
            github(f"{rulesets}/{number}", "PUT", wanted["ruleset"])

    def _environment(self, path: str, body: dict[str, Any]) -> None:
        if "reviewers" in body:
            # Missing from GitHub's API description, but its Terraform provider sends it. If it is
            # refused, the comparison afterwards says that a person must set it.
            try:
                self.github(path, "PUT", body | {"can_admins_bypass": False})
                return
            except GitHubError as error:
                if error.status not in {400, 422}:
                    raise
        self.github(path, "PUT", body)

    def _set(self, path: str, method: str, wanted: dict[str, Any], *, whole: bool = False) -> None:
        """Send only what differs. GitHub refuses a setting that the organization already fixes."""
        shown = self.github(path)
        different = {k: v for k, v in wanted.items() if shown.get(k) != v}
        if different:
            self.github(path, method, wanted if whole else different)

    def _only_main(self, path: str) -> None:
        found = self.github(f"{path}?per_page=100")["branch_policies"]
        for policy in found:
            if not self._is_main(policy):
                self.github(f"{path}/{policy['id']}", "DELETE")
        if not any(map(self._is_main, found)):
            self.github(path, "POST", {"name": "main", "type": "branch"})

    @staticmethod
    def _is_main(policy: dict[str, Any]) -> bool:
        return (policy["name"], policy.get("type", "branch")) == ("main", "branch")

    def _ruleset_id(self) -> int | None:
        found = self.github(f"{self.path}/rulesets?includes_parents=false&per_page=100")
        name = self.wanted["ruleset"]["name"]
        return next((int(item["id"]) for item in found if item["name"] == name), None)

    # Comparing

    def check(self) -> Result:
        """Compare everything. One failed request does not hide the other results."""
        for name, compare in {
            "repository": self._repository,
            "Actions": self._actions,
            "environments": self._environments,
            "branch rules": self._branch_rules,
            "access": self._access,
            "stored credentials": self._credentials,
        }.items():
            try:
                compare()
            except GitHubError as error:
                self.result.problems.append(f"{name}: {error}")
            except (KeyError, TypeError, AttributeError, ValueError):
                self.result.problems.append(f"{name}: GitHub returned an unexpected answer")
        return self.result

    def _repository(self) -> None:
        shown = self.github(self.path)
        same = {
            "id": self.entry["repository_id"],
            "full_name": self.entry["repository"],
            "owner": {"id": self.entry["owner_id"]},
        }
        self._compare("repository", same | self.wanted["repository"], shown)
        analysis = shown.get("security_and_analysis") or {}
        for name in ("secret_scanning", "secret_scanning_push_protection"):
            if analysis.get(name, {}).get("status") != "enabled":
                self.result.notices.append(f"{name} is off or not shown; it needs a paid licence")

    def _actions(self) -> None:
        path = f"{self.path}/actions/permissions"
        shown = self.github(path)
        self._compare("actions", self.wanted["actions"], shown)
        if shown.get("allowed_actions") == "selected":
            chosen = self.github(f"{path}/selected-actions")
            self._compare("actions", self.wanted["selected_actions"], chosen)
        self._compare("actions", self.wanted["workflow_token"], self.github(f"{path}/workflow"))

    def _environments(self) -> None:
        listed = self.github(f"{self.path}/environments?per_page=100")["environments"]
        found = {item["name"]: item for item in listed}
        for name, reviewers in self.environments.items():
            if name not in found:
                self.result.findings.append(f"environment {name} does not exist")
                continue
            shown = found[name]
            self._compare(f"environment {name}", {"deployment_branch_policy": BRANCHES}, shown)
            path = f"{self.path}/environments/{name}/deployment-branch-policies?per_page=100"
            policies = self.github(path)["branch_policies"]
            if len(policies) != 1 or not self._is_main(policies[0]):
                names = sorted(str(policy["name"]) for policy in policies)
                self.result.findings.append(f"environment {name} accepts {names}, not only main")
            if reviewers:
                self._reviewers(name, reviewers, shown)
        for name in found:
            self._no_secrets(f"environments/{quote(name, safe='')}/secrets", f"environment {name}")

    def _reviewers(self, name: str, team: str, shown: dict[str, Any]) -> None:
        rules = [r for r in shown["protection_rules"] if r["type"] == "required_reviewers"]
        if not rules:
            self.result.findings.append(f"environment {name} has no reviewers")
            return
        who = [
            f"{item['type']} {item['reviewer'].get('slug') or item['reviewer'].get('login')}"
            for item in rules[0]["reviewers"]
        ]
        self._compare(f"environment {name} reviewers", [f"Team {team}"], who)
        wanted = {"prevent_self_review": True}
        self._compare(f"environment {name}", wanted, rules[0])
        self._compare(f"environment {name}", {"can_admins_bypass": False}, shown)

    def _branch_rules(self) -> None:
        self._ruleset(self.github, self.path, self.wanted["ruleset"], "the rules for main")
        query = "rule_suite_result=bypass&time_period=week&per_page=100"
        for item in self.github(f"{self.path}/rulesets/rule-suites?{query}"):
            text = f"{item['actor_name']} bypassed the rules for {item['ref']}"
            self.result.findings.append(f"{text} at {item['pushed_at']}")

    def _access(self) -> None:
        for team in self.teams.keys() - self.wanted["teams"].keys():
            # The organization check compares the shared teams once for all customers.
            privacy = self.github(f"/orgs/{self.owner}/teams/{team}")["privacy"]
            self._compare(f"team {team}.privacy", self.wanted["team_privacy"], privacy)
        shown = {}
        for team in self.github(f"{self.path}/teams?per_page=100"):
            if team.get("access_source", "direct") == "direct":
                shown[team["slug"]] = team["permission"]
            else:
                text = f"team {team['slug']} has access through the {team['access_source']}"
                self.result.notices.append(text)
        for team in sorted(self.teams.keys() | shown.keys()):
            wanted, role = self.teams.get(team, "no access"), shown.get(team, "no access")
            self._compare(f"team {team}", wanted, role)
        people = f"{self.path}/collaborators?per_page=100&affiliation="
        for person in self.github(f"{people}outside"):
            self.result.findings.append(f"{person['login']} has access from outside")
        # GitHub does not say whether this comes from the organization or from the repository.
        admins = sorted(p["login"] for p in self.github(f"{people}direct&permission=admin"))
        self.result.notices.append(f"administrators: {', '.join(admins) or 'none'}")

    def _credentials(self) -> None:
        self._no_secrets("actions/secrets", "the repository")
        self._no_secrets("actions/organization-secrets", "the organization")
        self._no_secrets("dependabot/secrets", "Dependabot")
        for key in self.github(f"{self.path}/keys?per_page=100"):
            self.result.findings.append(f"deploy key {key['title']} exists")

    def _no_secrets(self, path: str, where: str) -> None:
        shown = self.github(f"{self.path}/{path}?per_page=100")
        if shown["total_count"]:
            names = ", ".join(item["name"] for item in shown["secrets"])
            self.result.findings.append(f"secrets of {where}: {names}")


def summary(results: dict[str, Result], other: list[str]) -> str:
    lines = [f"## GitHub settings of {len(results)} customer repositories", ""]
    problems = [*other, *(f"{k}: {text}" for k, r in results.items() for text in r.problems)]
    findings = [f"{k}: {text}" for k, r in results.items() for text in r.findings]
    notices = [f"{k}: {text}" for k, r in results.items() for text in r.notices]
    if problems:
        lines += ["**Not checked.** Nothing is known about these:", "", *code_block(problems)]
    if findings:
        lines += ["**Different from the baseline:**", "", *code_block(findings)]
    if not problems and not findings:
        lines += ["All settings match the baseline.", ""]
    if notices:
        lines += ["For information:", "", *code_block(notices)]
    return "\n".join(lines)
