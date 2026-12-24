"""A minimal local Compute Engine and Cloud DNS, covering only what shared networks need."""

import json
import re
from typing import Any

Reply = tuple[int, dict[str, Any]]


def _error(code: int, status: str, message: str) -> Reply:
    return code, {"error": {"code": code, "message": message, "status": status}}


class FakeNetwork:
    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self.hosts: dict[str, str] = {}
        self.enabled_hosts: set[str] = set()
        self.subnet_access: dict[str, dict[str, set[str]]] = {}
        self.log: list[str] = []
        self.refuse: str | None = None
        self.url = ""

    def named(self, kind: str, project: str) -> dict[str, dict[str, Any]]:
        """Everything of one kind in one project, by name."""
        found = {
            path: item
            for path, item in self.items.items()
            if path.startswith(f"projects/{project}/") and path.split("/")[-2] == kind
        }
        return {item["name"]: item for item in found.values()}

    def _done(self) -> Reply:
        return 200, {"kind": "compute#operation", "name": "op-1", "status": "DONE", "progress": 100}

    def handle(self, method: str, path: str, query: dict[str, str], body: bytes) -> Reply:
        request = json.loads(body) if body else {}
        if method != "GET":
            self.log.append(f"{method} {path}")
            if self.refuse and self.refuse in path:
                return _error(403, "PERMISSION_DENIED", "denied")
        if re.search(r"/operations/[^/]+$", path):
            return self._done()
        if found := re.match(r"projects/([^/]+)(?:/(\w+Xpn\w+))?$", path):
            return self._sharing(found[1], found[2], request)
        if found := re.match(r"(.+/subnetworks/[^/]+)/((?:get|set)IamPolicy)$", path):
            return self._access(found[1], found[2], request)
        if found := re.match(r"(.+/firewallPolicies/[^/]+)/(\w+)$", path):
            return self._policy(found[1], found[2], query, request)
        return self._resource(method, path, query, request)

    def _sharing(self, project: str, action: str | None, request: dict[str, Any]) -> Reply:
        if action == "enableXpnHost":
            self.enabled_hosts.add(project)
            return self._done()
        if action == "enableXpnResource":
            if project not in self.enabled_hosts:
                return _error(400, "FAILED_PRECONDITION", "not a host project")
            self.hosts[request["xpnResource"]["id"]] = project
            return self._done()
        if action == "disableXpnResource":
            del self.hosts[request["xpnResource"]["id"]]
            return self._done()
        if action == "getXpnHost":
            return 200, {"name": self.hosts[project]} if project in self.hosts else {}
        if action is None:
            status = "HOST" if project in self.enabled_hosts else "UNSPECIFIED_XPN_PROJECT_STATUS"
            return 200, {"name": project, "xpnProjectStatus": status}
        return _error(501, "UNIMPLEMENTED", f"unexpected {action}")

    def _access(self, subnet: str, action: str, request: dict[str, Any]) -> Reply:
        if action == "setIamPolicy":
            bindings = request["policy"].get("bindings", [])
            self.subnet_access[subnet] = {b["role"]: set(b["members"]) for b in bindings}
        current = self.subnet_access.get(subnet, {})
        bindings = [{"role": role, "members": sorted(who)} for role, who in current.items()]
        return 200, {"version": 1, "etag": "e", "bindings": bindings}

    def _policy(
        self, policy: str, action: str, query: dict[str, str], request: dict[str, Any]
    ) -> Reply:
        if policy not in self.items:
            return _error(404, "NOT_FOUND", "not found")
        rules, attached = (self.items[policy].setdefault(k, {}) for k in ("rules", "associations"))
        priority = int(query.get("priority", request.get("priority", 0)))
        if action == "addRule" and priority in rules:
            return _error(400, "INVALID_ARGUMENT", "priority in use")
        if action == "addRule":
            rules[priority] = request
        elif action == "patchRule":
            rules[priority] |= request
        elif action == "removeRule":
            del rules[priority]
        elif action == "addAssociation":
            attached[request["name"]] = request
        elif action in ("getRule", "getAssociation"):
            item = rules.get(priority) if action == "getRule" else attached.get(query["name"])
            return (200, item) if item else _error(404, "NOT_FOUND", "not found")
        else:
            return _error(501, "UNIMPLEMENTED", f"unexpected {action}")
        return self._done()

    def _resource(
        self, method: str, path: str, query: dict[str, str], request: dict[str, Any]
    ) -> Reply:
        dns = "/managedZones" in path or "/policies" in path
        if method == "POST":
            if path.endswith("/changes"):
                return self._records(path.removesuffix("/changes"), request)
            path = f"{path}/{request['name']}"
            if path in self.items:
                return _error(409, "ALREADY_EXISTS", "already exists")
            self.items[path] = {**request, "selfLink": f"{self.url}/{path}", "id": "1"}
            if "/networks/" in path:
                self._default_route(path)
            return (200, self.items[path]) if dns else self._done()
        if path.endswith("/rrsets"):
            records = self.items[path.removesuffix("/rrsets")].get("records", [])
            wanted = {key: query[key] for key in ("name", "type") if key in query}
            found = [r for r in records if wanted.items() <= r.items()]
            return 200, {"rrsets": found}
        if re.search(r"/changes/[^/]+$", path):
            return 200, {"id": "1", "status": "done"}
        if path.endswith("/routes"):
            found = [item for name, item in self.items.items() if name.startswith(f"{path}/")]
            return 200, {"items": found}
        if path not in self.items:
            return _error(404, "NOT_FOUND", "not found")
        if method == "GET":
            return 200, self.items[path]
        if method == "PATCH":
            if request.get("ipCidrRange", (old := self.items[path]).get("ipCidrRange")) != old.get(
                "ipCidrRange"
            ):
                return _error(400, "INVALID_ARGUMENT", "a range cannot be replaced")
            self.items[path] |= request
            return self._done()
        # Networks and subnets hold everything else, so nothing may try to delete them.
        if method == "DELETE" and not re.search(r"/(sub)?networks/", path):
            del self.items[path]
            return self._done()
        return _error(501, "UNIMPLEMENTED", f"unexpected {method} {path}")

    def _default_route(self, network: str) -> None:
        """Like GCP, every new network starts with a way out to the internet."""
        name = "default-route-1"
        route = {"name": name, "destRange": "0.0.0.0/0", "network": f"{self.url}/{network}"}
        self.items[f"{network.split('/networks/')[0]}/routes/{name}"] = route

    def _records(self, zone: str, request: dict[str, Any]) -> Reply:
        records = self.items[zone].setdefault("records", [])
        for old in request.get("deletions", []):
            records[:] = [
                r for r in records if (r["name"], r["type"]) != (old["name"], old["type"])
            ]
        records.extend(request.get("additions", []))
        return 200, {**request, "id": "1", "status": "done"}
