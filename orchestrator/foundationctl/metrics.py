"""Reads measurements from Cloud Monitoring. No measurement contains customer data."""

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import urlencode

from foundationctl.gcs import CloudError, send

ZULU = "%Y-%m-%dT%H:%M:%SZ"


@dataclass(frozen=True)
class Series:
    labels: dict[str, str]  # Of the metric and of the resource it belongs to.
    points: list[tuple[datetime, float]]  # Newest first.


def _number(value: dict[str, Any]) -> float:
    if "distributionValue" in value:
        return float(value["distributionValue"].get("count", 0))
    return float(next(iter(value.values())))


@dataclass(frozen=True)
class Metrics:
    token: str = field(repr=False)
    endpoint: str = "https://monitoring.googleapis.com"
    attempts: int = 4

    def read(self, project: str, query: str, start: datetime, end: datetime) -> list[Series]:
        """Unprocessed measurements that a project can see, its own and those it monitors."""
        found: list[Series] = []
        page = ""
        while True:
            fields = {
                "filter": query,
                "interval.startTime": start.strftime(ZULU),
                "interval.endTime": end.strftime(ZULU),
                "view": "FULL",
                **({"pageToken": page} if page else {}),
            }
            url = f"{self.endpoint}/v3/projects/{project}/timeSeries?{urlencode(fields)}"
            body = send(self.token, "GET", url, None, "timeSeries", self.attempts)
            if body is None:
                return []  # Google does not know a metric before its first measurement.
            document = json.loads(body)
            if document.get("executionErrors") or document.get("unreachable"):
                raise CloudError("timeSeries failed: Google's answer is incomplete")
            for item in document.get("timeSeries", []):
                labels = {
                    **item.get("resource", {}).get("labels", {}),
                    **item.get("metric", {}).get("labels", {}),
                }
                points = [
                    (datetime.fromisoformat(p["interval"]["endTime"]), _number(p["value"]))
                    for p in item.get("points", [])
                ]
                found.append(Series(labels, sorted(points, reverse=True)))
            page = document.get("nextPageToken", "")
            if not page:
                return found
