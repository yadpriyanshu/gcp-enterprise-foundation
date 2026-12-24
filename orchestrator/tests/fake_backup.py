"""Minimal local Backup for GKE, and the service that creates Google's own accounts."""

import json
import re
from typing import Any

Reply = tuple[int, dict[str, Any]]
KINDS = {"backupPlans": "backupPlanId", "backupChannels": "backupChannelId"}
KINDS["restoreChannels"] = "restoreChannelId"
AGENTS = {
    "gkebackup.googleapis.com": "gcp-sa-gkebackup",
    "secretmanager.googleapis.com": "gcp-sa-secretmanager",
}


def _error(code: int, status: str, message: str) -> Reply:
    return code, {"error": {"code": code, "message": message, "status": status}}


class FakeBackup:
    """Deleting is absent on purpose: nothing may try it."""

    def __init__(self, projects: dict[str, dict[str, Any]]) -> None:
        self.projects = projects
        self.resources: dict[str, dict[str, Any]] = {}
        self.accounts: list[str] = []
        self.operations: dict[str, dict[str, Any]] = {}
        self.fail_plan = False
        # Project numbers that the test published without creating the projects here.
        self.numbers: dict[str, str] = {}

    def handle(self, method: str, path: str, query: dict[str, str], body: bytes) -> Reply:
        request = json.loads(body) if body else {}
        if path in self.operations:
            return 200, self.operations[path]
        if path.endswith(":generateServiceAgents"):
            parent = path.removesuffix(":generateServiceAgents")
            self.accounts.append(parent)
            number, producer = parent.split("/")[1], parent.rsplit("/", 1)[1]
            name = f"service-{number}@{AGENTS[producer]}.iam.gserviceaccount.com"
            agent = {"name": name, "principal": f"serviceAccount:{name}", "state": "ENABLED"}
            return 200, self._done(parent, {"serviceAgents": [agent]})
        kind = path.split("/")[4]
        if method == "POST":
            if kind == "backupPlans" and (refusal := self._refuse_plan(path, request)):
                return refusal
            name = f"{path}/{query[KINDS[kind]]}"
            if name in self.resources:
                return _error(409, "ALREADY_EXISTS", "already exists")
            made = {**request, "name": name, "etag": "e", "uid": "u"}
            if "destinationProject" in made:
                # The real answer holds the number, whatever was sent, and the ID beside it.
                numbers = {key: item["projectNumber"] for key, item in self.projects.items()}
                numbers |= self.numbers
                ids = {number: key for key, number in numbers.items()}
                sent = made["destinationProject"].split("/")[1]
                project = ids.get(sent, sent)
                made["destinationProjectId"] = project
                made["destinationProject"] = f"projects/{numbers.get(project, '700000000001')}"
            self.resources[name] = made
            return 200, self._done(name, made)
        if path not in self.resources:
            return _error(404, "NOT_FOUND", "not found")
        if method == "PATCH":
            for field in query["updateMask"].split(","):
                top = field.split(".")[0]
                self.resources[path][top] = request[top]
            return 200, self._done(path, self.resources[path])
        if method != "GET":
            return _error(501, "UNIMPLEMENTED", f"unexpected {method} {path}")
        return 200, self.resources[path]

    def _refuse_plan(self, path: str, request: dict[str, Any]) -> Reply | None:
        """A cluster in another project needs a channel to this one first."""
        if self.fail_plan:
            return _error(403, "PERMISSION_DENIED", "the key cannot be used")
        source = request["cluster"].split("/clusters/")[0]
        channels = [
            item
            for name, item in self.resources.items()
            if name.startswith(f"{source}/backupChannels/")
        ]
        if not any(item["destinationProjectId"] == path.split("/")[1] for item in channels):
            return _error(400, "FAILED_PRECONDITION", "no backup channel")
        return None

    def _done(self, name: str, response: dict[str, Any]) -> dict[str, Any]:
        place = re.match(r"projects/[^/]+/locations/[^/]+", name)
        assert place
        operation = f"{place[0]}/operations/operation-{len(self.operations)}"
        self.operations[operation] = {"name": operation, "done": True, "response": response}
        return self.operations[operation]
