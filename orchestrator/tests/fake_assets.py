"""Minimal local Cloud Asset Inventory: the two searches, in pages, for one small organization."""

import json
from typing import Any

ORG = "organizations/123456789012"
MANAGER = "cloudresourcemanager.googleapis.com"
DEPLOY = "serviceAccount:tf-{}@customer-a-iden-x1.iam.gserviceaccount.com"
LABELS = {
    "customer_id": "customer-a",
    "environment": "shared",
    "application": "foundation",
    "cost_center": "platform",
    "owner": "platform-team",
}


class FakeAssets:
    def __init__(self) -> None:
        self.resources: dict[str, list[dict[str, Any]]] = {}
        self.policies: list[dict[str, Any]] = []
        self.fail: str | None = None
        self.page = 2  # Small, so that every test also covers paging.
        for number, key in enumerate(("iden", "stat", "logs", "netp"), 1):
            self.project(f"customer-a-{key}-x1", str(number))
        self.bind(f"//{MANAGER}/{ORG}", "roles/orgpolicy.policyAdmin", "apply-orgpolicy")
        self.bind(f"//{MANAGER}/{ORG}", "roles/resourcemanager.tagViewer", "apply-organization")
        self.policy(ORG, "storage.publicAccessPrevention")

    def project(self, name: str, number: str, **changes: Any) -> None:
        item = {
            "name": f"//{MANAGER}/projects/{name}",
            "project": f"projects/{number}",
            "folders": ["folders/9"],
            "labels": LABELS,
            "state": "ACTIVE",
            "additionalAttributes": {"projectId": name},
        }
        self.resources.setdefault(f"{MANAGER}/Project", []).append(item | changes)

    def policy(self, scope: str, constraint: str) -> None:
        item: dict[str, Any] = {
            "name": f"//orgpolicy.googleapis.com/{scope}/policies/{constraint}",
            "folders": ["folders/9"] if scope != ORG else [],
        }
        if scope.startswith("projects/"):
            item["project"] = scope
        self.resources.setdefault("orgpolicy.googleapis.com/Policy", []).append(item)

    def key(self, account: str, kind: str | None) -> None:
        resource = {"keyType": kind} if kind else {}
        item = {
            "name": f"//iam.googleapis.com/projects/p/serviceAccounts/{account}/keys/k",
            "project": "projects/4",
            "versionedResources": [{"version": "v1", "resource": resource}],
        }
        self.resources.setdefault("iam.googleapis.com/ServiceAccountKey", []).append(item)

    def bind(self, resource: str, role: str, *members: str, condition: str = "") -> None:
        """Members without a colon are short names of deployment accounts."""
        kinds = {"organizations": f"{MANAGER}/Organization", "projects": f"{MANAGER}/Project"}
        kind = kinds.get(resource.split("/")[3], "storage.googleapis.com/Bucket")
        special = {"allUsers", "allAuthenticatedUsers"}
        named = [m if ":" in m or m in special else DEPLOY.format(m) for m in members]
        binding: dict[str, Any] = {"role": role, "members": named}
        if condition:
            binding["condition"] = {"expression": condition}
        item: dict[str, Any] = {"resource": resource, "assetType": kind}
        item["policy"] = {"bindings": [binding]}
        if not kind.endswith("Organization"):
            item |= {"project": "projects/4", "folders": ["folders/9"]}
        self.policies.append(item)

    def handle(self, path: str, query: dict[str, str]) -> tuple[int, dict[str, Any]]:
        scope, _, method = path.partition(":")
        if scope != ORG:
            return 403, {}
        if self.fail and self.fail in f"{method} {query.get('assetTypes', '')}":
            return 400, {}
        everything = method == "searchAllIamPolicies"
        found = self.policies if everything else self.resources.get(query["assetTypes"], [])
        if not everything:
            wanted = {"name", *query["readMask"].split(",")}
            found = [{k: v for k, v in item.items() if k in wanted} for item in found]
        start = int(query.get("pageToken", "0"))
        reply: dict[str, Any] = {"results": json.loads(json.dumps(found[start:][: self.page]))}
        if start + self.page < len(found):
            reply["nextPageToken"] = str(start + self.page)
        return 200, reply
