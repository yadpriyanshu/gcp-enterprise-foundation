"""Minimal local Security Command Center, Pub/Sub, Secret Manager and Artifact Registry."""

import json
import re
from typing import Any

Reply = tuple[int, dict[str, Any]]


def _error(code: int, status: str, message: str) -> Reply:
    return code, {"error": {"code": code, "message": message, "status": status}}


class FakeSecurity:
    """Deletion is absent on purpose: nothing may try it."""

    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self.access: dict[str, dict[str, set[str]]] = {}
        self.scc_active = True

    def handle(self, method: str, path: str, query: dict[str, str], body: bytes) -> Reply:
        request = json.loads(body) if body else {}
        if found := re.match(r"(.+):((?:get|set)IamPolicy)$", path):
            return self._access(found[1], found[2], request)
        if method == "POST":
            # Each service passes the new name in its own parameter.
            name = next(query[k] for k in ("configId", "secretId", "repository_id") if k in query)
            path = f"{path}/{name}"
            return self._create(path, request)
        if method == "PUT":
            return self._create(path, request)
        if path not in self.items:
            return _error(404, "NOT_FOUND", "not found")
        if method == "PATCH":
            self.items[path] |= request.get("topic", request)
        elif method != "GET":
            return _error(501, "UNIMPLEMENTED", f"unexpected {method} {path}")
        return 200, self.items[path]

    def _create(self, path: str, request: dict[str, Any]) -> Reply:
        if path in self.items:
            return _error(409, "ALREADY_EXISTS", "already exists")
        if "/notificationConfigs/" in path:
            if not self.scc_active:
                return _error(403, "PERMISSION_DENIED", "Security Command Center is not active")
            if request["pubsubTopic"] not in self.items:
                return _error(400, "INVALID_ARGUMENT", "the topic does not exist")
        self.items[path] = {**request, "name": path}
        if "/repositories/" in path:
            kind = "type.googleapis.com/google.devtools.artifactregistry.v1.Repository"
            response = {"@type": kind, **self.items[path]}
            name = f"{path.split('/repositories/')[0]}/operations/1"
            return 200, {"name": name, "done": True, "response": response}
        return 200, self.items[path]

    def _access(self, resource: str, action: str, request: dict[str, Any]) -> Reply:
        if resource not in self.items:
            return _error(404, "NOT_FOUND", "not found")
        if action == "setIamPolicy":
            bindings = request["policy"].get("bindings", [])
            self.access[resource] = {b["role"]: set(b["members"]) for b in bindings}
        current = self.access.get(resource, {})
        bindings = [{"role": role, "members": sorted(who)} for role, who in current.items()]
        return 200, {"version": 1, "etag": "e", "bindings": bindings}
