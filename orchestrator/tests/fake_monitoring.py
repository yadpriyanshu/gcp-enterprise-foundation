"""Minimal local Cloud Monitoring, plus the metrics that Cloud Logging derives from logs."""

import json
import re
from typing import Any

Reply = tuple[int, dict[str, Any]]


def _error(code: int, status: str, message: str) -> Reply:
    return code, {"error": {"code": code, "message": message, "status": status}}


class FakeMonitoring:
    def __init__(self, projects: dict[str, dict[str, Any]]) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self.scope: dict[str, set[str]] = {}
        self.projects = projects
        # Google may need minutes before an alert can use a new log metric.
        self.metrics_ready = True
        self.series: list[dict[str, Any]] = []
        self.reader = "customer-a-logs-x1"
        self.partial: dict[str, Any] = {}

    def of(self, kind: str) -> dict[str, dict[str, Any]]:
        """Items of one kind by the name that people see."""
        found = {name: item for name, item in self.items.items() if f"/{kind}/" in name}
        return {item.get("displayName", item["name"]): item for item in found.values()}

    def measure(self, metric: str, resource: str, value: Any, *times: str, **labels: str) -> None:
        """One time series. Labels go to the resource, except those that belong to the metric."""
        own = {k: labels.pop(k) for k in ("table", "state", "condition", "status") if k in labels}
        item = {
            "metric": {"type": metric, "labels": own},
            "resource": {"type": resource, "labels": labels},
            "points": [{"interval": {"endTime": time}, "value": value} for time in times],
        }
        self.series.append(item)

    def read(self, project: str, query: dict[str, str]) -> Reply:
        """Applies the filter as Google documents it, and answers with one series at a time."""
        if project != self.reader:
            return _error(403, "PERMISSION_DENIED", "denied")
        wanted = {}
        for part in query["filter"].split(" AND "):
            if not (match := re.fullmatch(r'([a-z_.]+)="([^"]*)"', part)):
                return _error(400, "INVALID_ARGUMENT", f"bad filter {part}")
            wanted[match[1]] = match[2]
        if wanted["metric.type"] not in {item["metric"]["type"] for item in self.series}:
            return _error(404, "NOT_FOUND", "Cannot find metric")
        found = []
        for item in self.series:
            facts = {f"{part}.type": item[part]["type"] for part in ("metric", "resource")}
            for part in ("metric", "resource"):
                facts |= {f"{part}.labels.{k}": v for k, v in item[part]["labels"].items()}
            start, end = query["interval.startTime"], query["interval.endTime"]
            points = [p for p in item["points"] if start <= p["interval"]["endTime"] <= end]
            if points and all(facts.get(key) == value for key, value in wanted.items()):
                found.append({**item, "points": points})
        place = int(query.get("pageToken", "0"))
        reply: dict[str, Any] = {"timeSeries": found[place : place + 1], **self.partial}
        if place + 1 < len(found):
            reply["nextPageToken"] = str(place + 1)
        return 200, reply

    def handle(self, method: str, path: str, body: bytes) -> Reply:
        request = json.loads(body) if body else {}
        if path.startswith("locations/global/metricsScopes/"):
            return self._scope(method, path, request)
        if method == "POST":
            return self._create(path, request)
        if path not in self.items:
            return _error(404, "NOT_FOUND", "not found")
        if method in ("PATCH", "PUT"):
            self.items[path] |= {k: v for k, v in request.items() if k != "name"}
        elif method == "DELETE" and "/notificationChannels/" in path:
            if any(path in item.get("notificationChannels", []) for item in self.items.values()):
                return _error(400, "FAILED_PRECONDITION", "the channel is used by an alert")
            return 200, self.items.pop(path) and {}
        elif method != "GET":
            return _error(501, "UNIMPLEMENTED", f"unexpected {method} {path}")
        return 200, self.items[path]

    def _create(self, path: str, request: dict[str, Any]) -> Reply:
        name = f"{path}/{len(self.items)}"
        if path.endswith("/metrics"):
            # Unlike the others, a log metric keeps its short name.
            self.items[f"{path}/{request['name']}"] = request
            return 200, request
        if path.endswith("/alertPolicies"):
            if missing := set(request["notificationChannels"]) - self.items.keys():
                return _error(400, "INVALID_ARGUMENT", f"unknown channels {missing}")
            project = path.removesuffix("/alertPolicies")
            for metric in re.findall(r"logging\.googleapis\.com/user/([a-z-]+)", str(request)):
                if not self.metrics_ready or f"{project}/metrics/{metric}" not in self.items:
                    return _error(404, "NOT_FOUND", f"Cannot find metric that matches {metric}")
        self.items[name] = {**request, "name": name}
        return 200, self.items[name]

    def _scope(self, method: str, path: str, request: dict[str, Any]) -> Reply:
        scope, _, project = path.removeprefix("locations/global/metricsScopes/").partition("/")
        members = self.scope.setdefault(scope, set())
        if method == "POST":
            project_id = request["name"].rsplit("/", 1)[1]
            members.add(self.projects[project_id]["projectNumber"])
            return 200, {"name": "operations/1", "done": True, "response": {"@type": "x"}}
        if method == "DELETE":
            members.discard(project.removeprefix("projects/"))
            return 200, {"name": "operations/1", "done": True, "response": {"@type": "x"}}
        base = f"locations/global/metricsScopes/{scope}"
        listed = [{"name": f"{base}/projects/{number}"} for number in sorted(members)]
        return 200, {"name": base, "monitoredProjects": listed}
