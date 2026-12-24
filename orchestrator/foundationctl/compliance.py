"""Checks the live organization for what Terraform cannot see. Only reads.

Cloud Asset Inventory can lag behind or miss resources. An answer that lacks things which
certainly exist therefore counts as a failed check, never as a clean one.
"""

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date
from typing import Any
from urllib.parse import urlencode

from foundationctl.gcs import CloudError, send
from foundationctl.loading import FRAMEWORK_ROOT, load_yaml
from foundationctl.pipeline import Target

RESOURCE_MANAGER = "cloudresourcemanager.googleapis.com"
ORGANIZATION = f"{RESOURCE_MANAGER}/Organization"
FIELDS = "name,project,folders"
MEMBERS = "iam.allowedPolicyMemberDomains"
PUBLIC = {"allUsers", "allAuthenticatedUsers"}
# Google's own agents hold only roles made for them. Its API agent is Editor by default.
AGENT_ROLE = re.compile(r"roles/[A-Za-z.]+[.][A-Za-z]*[sS]erviceAgent")
AGENT = re.compile(r"serviceAccount:[a-z0-9-]+@gcp-sa-[a-z0-9-]+[.]iam[.]gserviceaccount[.]com")
API_AGENT = re.compile(r"serviceAccount:[0-9]+@cloudservices[.]gserviceaccount[.]com")
# Google Apps Script creates these for its own use.
SCRIPT_PROJECT = re.compile(r"sys-[0-9]+")

Item = dict[str, Any]


class ComplianceError(Exception):
    """A check could not be completed. The message is safe to show in a job log."""


@dataclass(frozen=True)
class Inventory:
    """The two search calls of Cloud Asset Inventory."""

    token: str = field(repr=False)
    organization: str
    endpoint: str = "https://cloudasset.googleapis.com"
    attempts: int = 4

    def _search(self, method: str, query: list[tuple[str, str]]) -> list[Item]:
        found: list[Item] = []
        page = ""
        while True:
            fields = [*query, ("pageSize", "500"), *([("pageToken", page)] if page else [])]
            url = f"{self.endpoint}/v1/{self.organization}:{method}?{urlencode(fields)}"
            body = send(self.token, "GET", url, None, method, self.attempts)
            if body is None:
                raise CloudError(f"{method} failed: HTTP 404")
            document = json.loads(body)
            found += document.get("results", [])
            page = document.get("nextPageToken", "")
            if not page:
                return found

    def resources(self, kind: str, fields: str) -> list[Item]:
        return self._search("searchAllResources", [("assetTypes", kind), ("readMask", fields)])

    def bindings(self) -> list[tuple[Item, Item]]:
        """Every binding in the organization, with the resource it is set on.

        They are filtered here and not by Google, because a query that Google reads differently
        would find nothing, which looks the same as a clean result.
        """
        items = self._search("searchAllIamPolicies", [])
        return [(item, one) for item in items for one in item["policy"].get("bindings", [])]


@dataclass(frozen=True)
class Report:
    findings: list[Item]
    notices: list[Item]
    problems: list[str]


def _finding(check: str, resource: str, detail: str, members: Iterable[str] = ()) -> Item:
    name = resource.removeprefix("//")
    return {"check": check, "resource": name, "detail": detail, "members": sorted(members)}


class Compliance:
    def __init__(
        self,
        target: Target,
        inventory: Inventory,
        project_ids: dict[str, str],
        *,
        policies_deployed: bool,
        today: date,
    ) -> None:
        self.target, self.inventory = target, inventory
        bootstrap = {target.identity_project, target.state_project}
        self.expected = {*bootstrap, *project_ids.values()}
        # Projects of the platform itself, as opposed to those that the customer asked for.
        own = target.config.spec.projects.additional
        self.shared = bootstrap | {name for key, name in project_ids.items() if key not in own}
        self.policies_deployed = policies_deployed
        self.baseline = load_yaml(FRAMEWORK_ROOT / "baselines" / "compliance.yaml")
        access = target.config.spec.access
        emails = (*access.break_glass_accounts, *access.organization_admins)
        self.trusted = {email.casefold() for email in emails}
        dated = load_yaml(target.exceptions_file)["exceptions"]
        self.exceptions = [e for e in dated if date.fromisoformat(e["expires_on"]) > today]
        self.expired = [e for e in dated if e not in self.exceptions]
        self.notices: list[Item] = []
        self.projects: dict[str, Item] = {}  # by "projects/<number>"
        self.bindings: list[tuple[Item, Item]] | None = None

    @property
    def organization(self) -> str:
        return self.inventory.organization

    def run(self) -> Report:
        findings = [
            _finding("EXCEPTION-EXPIRED", item["scope"], f"{item['id']} on {item['control']}")
            for item in self.expired
        ]
        problems: list[str] = []
        checks: list[tuple[str, Callable[[], list[Item]]]] = [
            # First, because the others need the list of projects.
            ("project labels", self.labels),
            ("public access", self.public_access),
            ("organization access", self.organization_access),
            ("powerful roles", self.privileged_roles),
            ("access of single people", self.direct_access),
            ("organization policies", self.policy_overrides),
            ("service account keys", self.keys),
        ]
        for name, check in checks:
            try:
                findings += check()
            except (CloudError, ComplianceError) as error:
                problems.append(f"{name}: {error}")
            except (KeyError, TypeError, AttributeError, ValueError):
                problems.append(f"{name}: Google returned an unexpected answer")
        self.notices += self.unmanaged()
        return Report(findings, self.notices, problems)

    # Helpers

    def _bindings(self) -> list[tuple[Item, Item]]:
        if self.bindings is None:
            found = self.inventory.bindings()
            ours = {f"serviceAccount:{self.target.email('tf-apply-organization')}"}
            if not any(
                item["assetType"] == ORGANIZATION and ours & set(binding["members"])
                for item, binding in found
            ):
                raise ComplianceError("the inventory does not show the access bootstrap granted")
            self.bindings = found
        return self.bindings

    def _excepted(self, control: str, item: Item) -> bool:
        """An approved exception names one project or folder and covers what is inside it."""
        project = self.projects.get(item.get("project", ""), {})
        scopes = {f"projects/{project.get('id')}", *item.get("folders", [])}
        return any(e["control"] == control and e["scope"] in scopes for e in self.exceptions)

    def _trusted(self, member: str) -> bool:
        kind, _, email = member.partition(":")
        return kind in {"user", "group", "serviceAccount"} and email.casefold() in self.trusted

    def _strangers(self, binding: Item) -> set[str]:
        """Members that neither the customer nor Google explains."""
        role = binding["role"]
        return {
            member
            for member in binding["members"]
            if not self._trusted(member)
            and not member.startswith("deleted:")
            and not (AGENT_ROLE.fullmatch(role) and AGENT.fullmatch(member))
            and not (role == "roles/editor" and API_AGENT.fullmatch(member))
        }

    # Checks

    def labels(self) -> list[Item]:
        fields = "name,project,folders,labels,state,additionalAttributes"
        for item in self.inventory.resources(f"{RESOURCE_MANAGER}/Project", fields):
            name = item.get("additionalAttributes", {}).get("projectId")
            item["id"] = name or item["name"].rsplit("/", 1)[1]
            self.projects[item["project"]] = item
        known = {item["id"]: item for item in self.projects.values()}
        if missing := sorted(self.expected - known.keys()):
            raise ComplianceError(f"the inventory does not list {', '.join(missing)}")
        found = []
        for name in sorted(self.expected):
            labels = known[name].get("labels", {})
            lacks = [key for key in self.baseline["required_labels"] if not labels.get(key)]
            if lacks:
                found.append(_finding("LABELS", f"projects/{name}", f"lacks {', '.join(lacks)}"))
        return found

    def unmanaged(self) -> list[Item]:
        return [
            _finding("UNMANAGED", f"projects/{item['id']}", "is not managed by this framework")
            for item in sorted(self.projects.values(), key=lambda item: str(item["id"]))
            if item["id"] not in self.expected
            and not SCRIPT_PROJECT.fullmatch(item["id"])
            and item.get("state", "ACTIVE") == "ACTIVE"
        ]

    def public_access(self) -> list[Item]:
        found = []
        for item, binding in self._bindings():
            bucket = item["assetType"] == "storage.googleapis.com/Bucket"
            control = "storage.publicAccessPrevention" if bucket else MEMBERS
            exposed = PUBLIC & set(binding["members"])
            if exposed and not self._excepted(control, item):
                found.append(_finding("PUBLIC-ACCESS", item["resource"], binding["role"], exposed))
        return found

    def organization_access(self) -> list[Item]:
        accounts = {
            f"serviceAccount:{self.target.email(account)}": roles
            for account, roles in self.baseline["organization_access"].items()
        }
        organization_id = self.organization.removeprefix("organizations/")
        conditions = {
            f"serviceAccount:{self.target.email(account)}": limits
            for account, limits in conditioned_access(organization_id).items()
        }
        found = []
        for item, binding in self._bindings():
            if item["assetType"] != ORGANIZATION:
                continue
            role = binding["role"].removeprefix(f"{self.organization}/roles/")
            odd = set()
            for member in self._strangers(binding):
                condition = binding.get("condition", {}).get("expression")
                limited = member not in conditions or condition in conditions[member]
                if role in accounts.get(member, []) and limited:
                    continue
                odd.add(member)
            if odd:
                found.append(
                    _finding("ORGANIZATION-ACCESS", item["resource"], binding["role"], odd)
                )
        return found

    def privileged_roles(self) -> list[Item]:
        roles = self.baseline["privileged_roles"]
        # Google makes the creator of a project its Owner. Deny rules cancel that access.
        creator = f"serviceAccount:{self.target.email('tf-apply-organization')}"
        found = []
        for item, binding in self._bindings():
            role = binding["role"]
            if role not in roles or item["assetType"] == ORGANIZATION:
                continue
            odd = self._strangers(binding)
            if creator in odd and role in {"roles/owner", "roles/resourcemanager.folderAdmin"}:
                # Deny rules cancel most of it, but not all of what Owner can do. Until a
                # customer administrator removes it, the scan is not clean.
                odd.remove(creator)
                text = f"{role} was given to its creator and must be removed"
                found.append(_finding("CREATOR-ACCESS", item["resource"], text))
            if odd:
                found.append(_finding("PRIVILEGED-ROLE", item["resource"], role, odd))
        return found

    def direct_access(self) -> list[Item]:
        """Only groups and service accounts may hold access to the platform's own projects."""
        found = []
        for item, binding in self._bindings():
            project = self.projects.get(item.get("project", ""), {}).get("id")
            if item["assetType"] != f"{RESOURCE_MANAGER}/Project" or project not in self.shared:
                continue
            if binding["role"] in self.baseline["privileged_roles"]:
                continue  # reported by the check above
            odd = {m for m in self._strangers(binding) if m.startswith(("user:", "domain:"))}
            if odd:
                found.append(_finding("DIRECT-ACCESS", item["resource"], binding["role"], odd))
        return found

    def policy_overrides(self) -> list[Item]:
        """The baseline is set on the organization. A policy below it can weaken it there."""
        controls = load_yaml(FRAMEWORK_ROOT / "baselines" / "controls.yaml")["controls"]
        names = {c["constraint"]: name for name, c in controls.items() if "constraint" in c}
        found, seen = [], False
        for item in self.inventory.resources("orgpolicy.googleapis.com/Policy", FIELDS):
            path = item["name"].removeprefix("//orgpolicy.googleapis.com/")
            scope, _, constraint = path.partition("/policies/")
            if constraint not in names:
                continue
            if scope == self.organization:
                seen = True
            elif not self._excepted(names[constraint], item):
                found.append(_finding("POLICY-OVERRIDE", scope, constraint))
        if self.policies_deployed and not seen:
            raise ComplianceError("the inventory does not show the organization's own policies")
        return found

    def keys(self) -> list[Item]:
        found = []
        kind = "iam.googleapis.com/ServiceAccountKey"
        for item in self.inventory.resources(kind, f"{FIELDS},versionedResources"):
            kinds = {v["resource"].get("keyType") for v in item.get("versionedResources", [])}
            # Google's own keys also appear. A key of unknown type is reported.
            if kinds != {"SYSTEM_MANAGED"}:
                found.append(_finding("SERVICE-ACCOUNT-KEY", item["name"], "is a long-lived key"))
        return found


# The tag that names the role of each foundation project. bootstrap/main.tf holds the same.
ROLE_TAG = "foundation-role"
TAGGED_LISTS = {
    "kms_project": "kms",
    "logs_project": "logs",
    "security_project": "security",
    "cost_project": "cost",
    "cluster_project": "cluster",
    "network_project": "network",
    "backup_project": "backup",
}


def grant_scope(organization_id: str, name: str) -> str:
    """Where one list of grantable roles applies, as bootstrap writes it into a condition."""
    if name == "folders":
        return "resource.type == 'cloudresourcemanager.googleapis.com/Folder'"
    if name == "projects":
        return "resource.type == 'cloudresourcemanager.googleapis.com/Project'"
    return f"resource.matchTag('{organization_id}/{ROLE_TAG}', '{TAGGED_LISTS[name]}')"


def iam_limits(organization_id: str) -> set[str]:
    """The conditions that bootstrap puts on the IAM deployer, one for each list of roles."""
    lists = load_yaml(FRAMEWORK_ROOT / "baselines" / "grantable_roles.yaml")["grantable_roles"]
    return {
        grant_scope(organization_id, name)
        + " && api.getAttribute('iam.googleapis.com/modifiedGrantsByRole', []).hasOnly(["
        + ", ".join(f"'{role}'" for role in roles)
        + "])"
        for name, roles in lists.items()
        if name != "people"
    }


def backup_limit(organization_id: str) -> str:
    """The backup roles apply only where clusters and their backups live."""
    return (
        f"{grant_scope(organization_id, 'backup_project')} || "
        f"{grant_scope(organization_id, 'cluster_project')}"
    )


def conditioned_access(organization_id: str) -> dict[str, set[str]]:
    """Organization grants that are only acceptable with one of these exact conditions."""
    backup = {backup_limit(organization_id)}
    return {
        "tf-apply-iam": iam_limits(organization_id),
        "tf-apply-backup": backup,
        "tf-plan-backup": backup,
    }
