"""Minimal local Cloud Billing budgets and BigQuery datasets."""

import json
from typing import Any

Reply = tuple[int, dict[str, Any]]


def _error(code: int, status: str, message: str) -> Reply:
    return code, {"error": {"code": code, "message": message, "status": status}}


def _copy(field: list[str], source: dict[str, Any], target: dict[str, Any]) -> None:
    """Take one masked field from the request. Like the real API, a missing one is cleared."""
    head, *rest = field
    if rest:
        _copy(rest, source.get(head) or {}, target.setdefault(head, {}))
        if not target[head]:
            del target[head]
    elif head in source:
        target[head] = source[head]
    else:
        target.pop(head, None)


class FakeCosts:
    def __init__(self) -> None:
        self.budgets: dict[str, dict[str, Any]] = {}
        self.datasets: dict[str, dict[str, Any]] = {}
        self.currency = "INR"
        self.can_manage_budgets = True

    def handle(self, method: str, path: str, query: dict[str, str], body: bytes) -> Reply:
        """Deletion is absent on purpose: nothing may try it."""
        request = json.loads(body) if body else {}
        if path.startswith("billingAccounts/"):
            return self._budget(method, path, query.get("updateMask", ""), request)
        return self._dataset(method, path, request)

    def _budget(self, method: str, path: str, mask: str, request: dict[str, Any]) -> Reply:
        if not self.can_manage_budgets:
            return _error(403, "PERMISSION_DENIED", "The caller does not have permission")
        if method in ("POST", "PATCH"):
            money = request.get("amount", {}).get("specifiedAmount", {})
            if money.get("currencyCode", self.currency) != self.currency:
                return _error(400, "INVALID_ARGUMENT", "currency differs from the billing account")
        if method == "POST":
            path = f"{path}/budget-{len(self.budgets)}"
            self.budgets[path] = {**request, "name": path}
        elif path not in self.budgets:
            return _error(404, "NOT_FOUND", "not found")
        elif method == "PATCH":
            for field in mask.split(","):
                _copy(field.split("."), request, self.budgets[path])
        elif method != "GET":
            return _error(501, "UNIMPLEMENTED", f"unexpected {method} {path}")
        return 200, self.budgets[path]

    def _dataset(self, method: str, path: str, request: dict[str, Any]) -> Reply:
        if method == "POST":
            path = f"{path}/{request['datasetReference']['datasetId']}"
            owner = {"role": "OWNER", "userByEmail": "creator@example.com"}
            self.datasets[path] = {"access": [owner], **request}
        elif path not in self.datasets:
            return _error(404, "NOT_FOUND", "not found")
        elif method in ("PUT", "PATCH"):
            self.datasets[path] |= request
        elif method != "GET":
            return _error(501, "UNIMPLEMENTED", f"unexpected {method} {path}")
        return 200, self.datasets[path]
