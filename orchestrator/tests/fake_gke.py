"""Minimal local GKE, Binary Authorization and service accounts."""

import json
import re
from typing import Any

Reply = tuple[int, dict[str, Any]]
OPEN_POLICY = {"defaultAdmissionRule": {"evaluationMode": "ALWAYS_ALLOW"}}


def _error(code: int, status: str, message: str) -> Reply:
    return code, {"error": {"code": code, "message": message, "status": status}}


class FakeGke:
    """Deleting a cluster is absent on purpose: nothing may try it."""

    def __init__(self) -> None:
        self.clusters: dict[str, dict[str, Any]] = {}
        self.pools: dict[str, dict[str, Any]] = {}
        self.image_policies: dict[str, dict[str, Any]] = {}
        self.accounts: dict[str, dict[str, Any]] = {}
        self.operations: dict[str, dict[str, Any]] = {}
        self.log: list[str] = []
        self.fail_creation = False

    def handle(self, method: str, path: str, body: bytes) -> Reply:
        request = json.loads(body) if body else {}
        if method != "GET":
            self.log.append(f"{method} {path}")
        if found := re.search(r"operations/([^/]+)$", path):
            return 200, self.operations[found[1]]
        if path.endswith("/policy"):
            return self._image_policy(method, path.split("/")[1], request)
        if "/serviceAccounts" in path:
            return self._account(method, path, request)
        if "/nodePools" in path:
            return self._pool(method, path, request)
        return self._cluster(method, path, request)

    def _image_policy(self, method: str, project: str, request: dict[str, Any]) -> Reply:
        """Every project has a policy from the start, and it allows everything."""
        name = f"projects/{project}/policy"
        if method == "PUT":
            self.image_policies[project] = request
        return 200, {**self.image_policies.get(project, OPEN_POLICY), "name": name}

    def _account(self, method: str, path: str, request: dict[str, Any]) -> Reply:
        if method == "GET" and path.endswith("/serviceAccounts"):
            prefix = f"{path}/"
            return 200, {"accounts": [a for k, a in self.accounts.items() if k.startswith(prefix)]}
        if method == "POST" and path.endswith((":disable", ":enable")):
            name, _, action = path.partition(":")
            if name not in self.accounts:
                return _error(404, "NOT_FOUND", "not found")
            self.accounts[name]["disabled"] = action == "disable"
            return 200, {}
        if method == "POST":
            project = path.split("/")[1]
            email = f"{request['accountId']}@{project}.iam.gserviceaccount.com"
            path = f"{path}/{email}"
            if path in self.accounts:
                return _error(409, "ALREADY_EXISTS", "already exists")
            extra = {"name": path, "email": email, "projectId": project, "uniqueId": "1"}
            self.accounts[path] = {**request["serviceAccount"], **extra}
        elif method != "GET":
            return _error(501, "UNIMPLEMENTED", f"unexpected {method} {path}")
        if path not in self.accounts:
            return _error(404, "NOT_FOUND", "not found")
        return 200, self.accounts[path]

    def _done(self, message: str = "") -> Reply:
        name = f"operation-{len(self.operations)}"
        self.operations[name] = {"name": name, "status": "DONE", "operationType": "UPDATE_CLUSTER"}
        if message:
            self.operations[name]["error"] = {"code": 9, "message": message}
        return 200, self.operations[name]

    def _cluster(self, method: str, path: str, request: dict[str, Any]) -> Reply:
        if method == "POST" and path.endswith("/clusters"):
            made = request["cluster"]
            path = f"{path}/{made['name']}"
            if path in self.clusters:
                return _error(409, "ALREADY_EXISTS", "already exists")
            made |= {
                "location": path.split("/")[3],
                "status": "ERROR" if self.fail_creation else "RUNNING",
                "currentMasterVersion": "1.36.6-gke.1",
                "endpoint": "10.0.16.2",
                "selfLink": f"https://container.googleapis.com/v1/{path}",
            }
            # GKE reports the network again, inside the network settings.
            made.setdefault("networkConfig", {}).update(
                {key: made[key] for key in ("network", "subnetwork")}
            )
            self.clusters[path] = made
            self.pools[f"{path}/nodePools/default-pool"] = {
                "name": "default-pool",
                "config": made.get("nodeConfig", {}),
                "initialNodeCount": made["initialNodeCount"],
                "status": "RUNNING",
            }
            return self._done("Not all instances running" if self.fail_creation else "")
        path, _, action = path.partition(":")
        if path not in self.clusters:
            return _error(404, "NOT_FOUND", "not found")
        cluster = self.clusters[path]
        if method == "GET":
            prefix = f"{path}/nodePools/"
            pools = [pool for name, pool in self.pools.items() if name.startswith(prefix)]
            return 200, {**cluster, "nodePools": pools}
        if method == "PUT":
            for name, value in request["update"].items():
                field = name.removeprefix("desired")
                cluster[field[0].lower() + field[1:]] = value
        elif action == "setMaintenancePolicy":
            cluster["maintenancePolicy"] = request["maintenancePolicy"]
        elif action == "setResourceLabels":
            cluster["resourceLabels"] = request["resourceLabels"]
        else:
            return _error(501, "UNIMPLEMENTED", f"unexpected {method} {path}:{action}")
        return self._done()

    def _pool(self, method: str, path: str, request: dict[str, Any]) -> Reply:
        path, _, action = path.partition(":")
        if method == "POST" and path.endswith("/nodePools"):
            made = request["nodePool"]
            path = f"{path}/{made['name']}"
            if path in self.pools:
                return _error(409, "ALREADY_EXISTS", "already exists")
            self.pools[path] = {**made, "status": "RUNNING", "version": "1.36.6-gke.1"}
            return self._done()
        if path.endswith("/nodePools"):
            prefix = f"{path}/"
            pools = [pool for name, pool in self.pools.items() if name.startswith(prefix)]
            return 200, {"nodePools": pools}
        if path not in self.pools:
            return _error(404, "NOT_FOUND", "not found")
        if method == "DELETE":
            del self.pools[path]
            return self._done()
        if method == "GET":
            return 200, self.pools[path]
        return _error(501, "UNIMPLEMENTED", f"unexpected {method} {path}:{action}")
