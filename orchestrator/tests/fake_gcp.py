"""A minimal local Google Cloud: storage, folders, policies, projects, access, logs and keys."""

import json
import re
import threading
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlsplit

from fake_assets import FakeAssets
from fake_backup import FakeBackup
from fake_costs import FakeCosts
from fake_gke import FakeGke
from fake_monitoring import FakeMonitoring
from fake_network import FakeNetwork
from fake_security import FakeSecurity

# Bootstrap allows the "projects" list on every project, and one more list on a project that
# carries the matching foundation-role tag. One condition must cover the whole request.
TAGGED_LISTS = {
    "kms": "kms_project",
    "logs": "logs_project",
    "sec": "security_project",
    "fin": "cost_project",
    "gkep": "cluster_project",
    "gken": "cluster_project",
    "netp": "network_project",
    "netn": "network_project",
    "bkup": "backup_project",
}
TAG_KEY = "tagKeys/281000000000001"
ROLE_TAGS = ("kms", "logs", "security", "cost", "cluster", "network", "backup")


class FakeGcp:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, int]] = {}
        self.tokens: set[str] = set()
        self.fail_writes_to: str | None = None
        self.page = 1000
        self.folders: dict[str, dict[str, Any]] = {}
        self.operations: dict[str, dict[str, Any]] = {}
        self.org_policies: dict[str, dict[str, Any]] = {}
        self.projects: dict[str, dict[str, Any]] = {}
        self.billing: dict[str, str] = {}
        self.services: dict[str, set[str]] = {}
        self.liens: list[dict[str, Any]] = []
        self.can_use_billing = True
        self.iam: dict[str, dict[str, set[str]]] = {}
        self.iam_writes: list[tuple[str, set[str]]] = []
        self.grantable: dict[str, list[str]] = {}
        self.network = FakeNetwork()
        self.security = FakeSecurity()
        self.costs = FakeCosts()
        self.assets = FakeAssets()
        self.gke = FakeGke()
        self.backup = FakeBackup(self.projects)
        self.monitoring = FakeMonitoring(self.projects)
        self.log_writer = "service-org-123456789012@gcp-sa-logging.iam.gserviceaccount.com"
        self.log_resources: dict[str, dict[str, Any]] = {}
        self.keys: dict[str, dict[str, Any]] = {}
        self.key_access: dict[str, dict[str, set[str]]] = {}
        self.fail_billing_link = False
        self.organization = "organizations/123456789012"
        self.tag_values = {
            f"tagValues/28200000000000{index}": {
                "name": f"tagValues/28200000000000{index}",
                "parent": TAG_KEY,
                "shortName": short,
                "namespacedName": f"123456789012/foundation-role/{short}",
            }
            for index, short in enumerate(ROLE_TAGS)
        }
        self.tag_bindings: list[dict[str, str]] = []
        self.refuse_folder: str | None = None
        self._generation = 0
        self._lock = threading.Lock()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                pass

            def _reply(self, code: int, body: bytes = b"", generation: int = 0) -> None:
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Content-Type", "application/json")
                self.send_header("X-Goog-Generation", str(generation))
                self.end_headers()
                self.wfile.write(body)

            def _body(self) -> bytes:
                if self.headers.get("Transfer-Encoding") != "chunked":
                    return self.rfile.read(int(self.headers.get("Content-Length") or 0))
                body = b""
                while size := int(self.rfile.readline(), 16):
                    body += self.rfile.read(size)
                    self.rfile.readline()
                self.rfile.readline()
                return body

            def _handle(self) -> None:
                fake.tokens.add(self.headers.get("Authorization", ""))
                body = self._body()
                url = urlsplit(self.path)
                query = {key: value[0] for key, value in parse_qs(url.query).items()}
                with fake._lock:
                    self._reply(*fake.handle(self.command, url.path, query, self.headers, body))

            do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _handle

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.network.url = f"{self.url}/compute/v1"
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def json(self, key: str) -> Any:
        return json.loads(self.objects[key][0])

    def _tags(
        self, method: str, name: str, query: dict[str, str], body: bytes
    ) -> tuple[int, dict[str, Any]]:
        """The organization's foundation-role tag, which bootstrap creates, and its bindings."""
        name = name.rstrip("/")
        if name == "tagKeys" and query.get("parent") == self.organization:
            key = {"name": TAG_KEY, "parent": self.organization, "shortName": "foundation-role"}
            return 200, {"tagKeys": [key | {"namespacedName": "123456789012/foundation-role"}]}
        if name == "tagValues" and query.get("parent") == TAG_KEY:
            return 200, {"tagValues": list(self.tag_values.values())}
        if name in self.tag_values:
            return 200, self.tag_values[name]
        if name == "tagBindings" and method == "POST":
            request = json.loads(body)
            if request["tagValue"] not in self.tag_values:
                return 404, {"error": {"code": 404, "message": "no tag", "status": "NOT_FOUND"}}
            parent, value = request["parent"], request["tagValue"]
            binding = {**request, "name": f"tagBindings/{quote(parent, safe='')}/{value}"}
            self.tag_bindings.append(binding)
            return 200, self._operation(binding)
        if name == "tagBindings":
            parent = query.get("parent")
            return 200, {"tagBindings": [b for b in self.tag_bindings if b["parent"] == parent]}
        return 404, {"error": {"code": 404, "message": "not found", "status": "NOT_FOUND"}}

    def _folders(self, method: str, name: str, body: bytes) -> tuple[int, dict[str, Any]]:
        """Resource Manager v3 folders. Deletion is absent on purpose: nothing may try it."""
        request = json.loads(body) if body else {}
        if method == "POST" and name == "folders":
            same = [f for f in self.folders.values() if f["parent"] == request["parent"]]
            title = request["displayName"]
            if title == self.refuse_folder or title in {f["displayName"] for f in same}:
                error = {"code": 409, "message": "folder name in use", "status": "ALREADY_EXISTS"}
                return 409, {"error": error}
            name = f"folders/{500000000000 + len(self.folders)}"
            self.folders[name] = {
                "name": name,
                "parent": request["parent"],
                "displayName": title,
                "state": "ACTIVE",
                "createTime": "2026-12-23T00:00:00Z",
            }
        elif name not in self.folders:
            return 404, {"error": {"code": 404, "message": "not found", "status": "NOT_FOUND"}}
        elif method == "PATCH":
            self.folders[name]["displayName"] = request["displayName"]
        elif method == "GET":
            return 200, self.folders[name]
        else:
            return 501, {"error": {"code": 501, "message": f"unexpected {method}"}}
        kind = "type.googleapis.com/google.cloud.resourcemanager.v3.Folder"
        response = {"@type": kind, **self.folders[name]}
        return 200, self._operation(response)

    def _iam(self, resource: str, action: str, body: bytes) -> tuple[int, dict[str, Any]]:
        """Reads and writes one access policy, limited to the roles bootstrap approved."""
        current = self.iam.setdefault(resource, {})
        if action == "setIamPolicy":
            bindings = json.loads(body)["policy"].get("bindings", [])
            wanted = {item["role"]: set(item["members"]) for item in bindings}
            changed = {r for r in {*current, *wanted} if current.get(r) != wanted.get(r)}
            # One condition must cover the whole request, so roles of two lists cannot mix.
            if resource.startswith("folders"):
                names: tuple[str, ...] = ("folders",)
            else:
                key = resource.removeprefix("projects/customer-a-").rpartition("-")[0]
                names = ("projects", *([TAGGED_LISTS[key]] if key in TAGGED_LISTS else []))
            if not any(changed <= set(self.grantable.get(name, [])) for name in names):
                error = {"code": 403, "message": "denied", "status": "PERMISSION_DENIED"}
                return 403, {"error": error}
            self.iam_writes.append((resource, changed))
            current = self.iam[resource] = wanted
        bindings = [{"role": role, "members": sorted(m)} for role, m in current.items()]
        return 200, {"version": 1, "etag": f"e{len(self.iam_writes)}", "bindings": bindings}

    def _operation(self, response: dict[str, Any]) -> dict[str, Any]:
        name = f"operations/cf.{len(self.operations)}"
        self.operations[name] = {"name": name, "done": True, "response": response}
        return self.operations[name]

    def _projects(self, method: str, path: str, body: bytes) -> tuple[int, dict[str, Any]]:
        """The Resource Manager v1, Cloud Billing, Service Usage and Compute calls for projects."""
        request = json.loads(body) if body else {}
        denied = 403, {"error": {"code": 403, "message": "denied", "status": "PERMISSION_DENIED"}}
        if path.endswith(":testIamPermissions"):
            return 200, {"permissions": request["permissions"] if self.can_use_billing else []}
        if path == "liens" and method == "POST":
            lien = {**request, "name": f"liens/p{len(self.liens)}"}
            self.liens.append(lien)
            return 200, lien
        if path == "liens":
            return 200, {"liens": self.liens}
        if path == "projects" and method == "POST":
            project_id, parent = request["projectId"], request["parent"]
            if project_id in self.projects:
                error = {"code": 409, "message": "project exists", "status": "ALREADY_EXISTS"}
                return 409, {"error": error}
            if f"folders/{parent['id']}" not in self.folders:
                return denied
            number = str(700000000000 + len(self.projects))
            made = {**request, "projectNumber": number, "lifecycleState": "ACTIVE"}
            self.projects[project_id] = made
            self.services[project_id] = set()
            return 200, self._operation(made)
        project_id, _, rest = path.removeprefix("projects/").partition("/")
        # GCP accepts the project number as well.
        numbers = {item.get("projectNumber"): key for key, item in self.projects.items()}
        project_id = numbers.get(project_id, project_id)
        if project_id not in self.projects:
            return denied  # GCP does not say whether a project exists.
        if not rest and method in ("GET", "PUT"):
            if method == "PUT":
                self.projects[project_id] |= request
            return 200, self.projects[project_id]
        if rest == "billingInfo":
            if method == "PUT":
                if self.fail_billing_link:
                    return denied
                self.billing[project_id] = request["billingAccountName"]
            return 200, {"billingAccountName": self.billing.get(project_id, "")}
        services = self.services[project_id]
        if rest == "services:batchEnable" or rest.endswith(":enable"):
            single = rest.removeprefix("services/").removesuffix(":enable")
            services.update(request.get("serviceIds") or [single])
            return 200, self._operation({})
        if rest == "services":
            names = [{"name": f"projects/{project_id}/services/{name}"} for name in services]
            return 200, {"services": names}
        return 501, {"error": {"code": 501, "message": path}}

    def _logging(
        self, method: str, name: str, query: dict[str, str], body: bytes
    ) -> tuple[int, dict[str, Any]]:
        """Log buckets, organization sinks and settings. A locked bucket refuses every change."""
        request = json.loads(body) if body else {}
        if name == f"{self.organization}/settings":
            settings = self.log_resources.setdefault(name, {"name": name})
            if method == "PATCH":
                settings |= request
            return 200, settings | {"loggingServiceAccountId": self.log_writer}
        if method == "POST":
            if name.endswith("/buckets:createAsync"):
                name = f"{name.removesuffix(':createAsync')}/{query['bucketId']}"
                self.log_resources[name] = {**request, "name": name}
                return 200, self._operation(self.log_resources[name])
            if name.endswith("/sinks"):
                name = f"{name}/{request['name']}"
                writer = f"serviceAccount:{self.log_writer}"
                self.log_resources[name] = {**request, "writerIdentity": writer}
        elif name not in self.log_resources:
            return 404, {"error": {"code": 404, "message": "not found", "status": "NOT_FOUND"}}
        elif method == "PATCH":
            if self.log_resources[name].get("locked"):
                error = {"code": 400, "message": "locked", "status": "FAILED_PRECONDITION"}
                return 400, {"error": error}
            masked = query["updateMask"].split(",")
            self.log_resources[name] |= {key: request[key] for key in masked if key in request}
        elif method != "GET":
            return 501, {"error": {"code": 501, "message": f"unexpected {method}"}}
        return 200, self.log_resources[name]

    def _kms(
        self, method: str, name: str, query: dict[str, str], body: bytes
    ) -> tuple[int, dict[str, Any]]:
        """Key rings and keys. Deletion is absent on purpose: nothing may try it."""
        request = json.loads(body) if body else {}
        name, _, action = name.partition(":")
        if action and name in self.keys:
            if action == "setIamPolicy":
                bindings = request["policy"].get("bindings", [])
                self.key_access[name] = {b["role"]: set(b["members"]) for b in bindings}
            current = self.key_access.get(name, {})
            shown = [{"role": role, "members": sorted(who)} for role, who in current.items()]
            return 200, {"version": 1, "etag": "e", "bindings": shown}
        if method == "POST":
            name = f"{name}/{query.get('cryptoKeyId') or query['keyRingId']}"
            self.keys[name] = {**request, "name": name}
        elif name not in self.keys:
            return 404, {"error": {"code": 404, "message": "not found", "status": "NOT_FOUND"}}
        elif method == "PATCH":
            masked = query["updateMask"].split(",")
            self.keys[name] |= {key: request[key] for key in masked if key in request}
        elif method != "GET":
            return 501, {"error": {"code": 501, "message": f"unexpected {method}"}}
        return 200, self.keys[name]

    def _org_policies(self, method: str, name: str, body: bytes) -> tuple[int, dict[str, Any]]:
        """Organization Policy v2. Like the real API, creating an existing policy fails."""
        request = json.loads(body) if body else {}
        if method == "POST":
            name = request["name"]
            if name in self.org_policies:
                error = {"code": 409, "message": "policy exists", "status": "ALREADY_EXISTS"}
                return 409, {"error": error}
        elif name not in self.org_policies:
            return 404, {"error": {"code": 404, "message": "not found", "status": "NOT_FOUND"}}
        if method in ("POST", "PATCH"):
            rules = [
                {key: value for key, value in rule.items() if value is not None}
                for rule in request["spec"]["rules"]
            ]
            self.org_policies[name] = {"name": name, "spec": {**request["spec"], "rules": rules}}
        elif method == "DELETE":
            del self.org_policies[name]
            return 200, {}
        return 200, self.org_policies[name]

    def _meta(self, key: str) -> bytes:
        bucket, name = key.split("/", 1)
        body, generation = self.objects[key]
        return json.dumps(
            {"bucket": bucket, "name": name, "generation": str(generation), "size": str(len(body))}
        ).encode()

    def handle(
        self, method: str, path: str, query: dict[str, str], headers: Any, body: bytes
    ) -> tuple[int, bytes, int]:
        if found := re.search(r"/v[13]/(operations/.+)$", path):
            return 200, json.dumps(self.operations[found[1]]).encode(), 0
        if path.startswith("/assets/v1/") and method == "GET":
            code, document = self.assets.handle(path.removeprefix("/assets/v1/"), query)
            return code, json.dumps(document).encode(), 0
        if found := re.match(r"/(?:compute|dns)/v1/(.+)$", path):
            code, document = self.network.handle(method, found[1], query, body)
            return code, json.dumps(document).encode(), 0
        if found := re.match(r"/(?:bigquery/v2|budgets/v1)/(.+)$", path):
            code, document = self.costs.handle(method, found[1], query, body)
            return code, json.dumps(document).encode(), 0
        if found := re.match(r"/(?:container|binaryauthorization|iam)/v1/(.+)$", path):
            code, document = self.gke.handle(method, unquote(found[1]), body)
            return code, json.dumps(document).encode(), 0
        if found := re.match(r"/(?:gkebackup|workloadidentity)/v1/(.+)$", path):
            code, document = self.backup.handle(method, found[1], query, body)
            return code, json.dumps(document).encode(), 0
        services = r"/(?:scc/v2|pubsub/v1|secretmanager/v1|artifactregistry/v1)/(.+)$"
        if found := re.match(services, path):
            code, document = self.security.handle(method, found[1], query, body)
            return code, json.dumps(document).encode(), 0
        if found := re.match(r"/monitoring/v3/projects/([^/]+)/timeSeries$", path):
            code, document = self.monitoring.read(found[1], query)
            return code, json.dumps(document).encode(), 0
        monitoring = r"/(?:monitoring/v[13]|logging/v2(?=/projects/[^/]+/metrics))/(.+)$"
        if found := re.match(monitoring, path):
            code, document = self.monitoring.handle(method, unquote(found[1]), body)
            return code, json.dumps(document).encode(), 0
        if found := re.match(r"/(logging|kms)/v[12]/(.+)$", path):
            service = self._logging if found[1] == "logging" else self._kms
            code, document = service(method, found[2], query, body)
            return code, json.dumps(document).encode(), 0
        if found := re.match(r"/v[13]/((?:projects|folders)/[^/:]+):((?:get|set)IamPolicy)$", path):
            code, document = self._iam(found[1], found[2], body)
            return code, json.dumps(document).encode(), 0
        if found := re.match(r"(?:/billing|/serviceusage)?/v1/(.+)$", path):
            code, document = self._projects(method, found[1], body)
            return code, json.dumps(document).encode(), 0
        if path.startswith("/v2/"):
            code, document = self._org_policies(method, path.removeprefix("/v2/"), body)
            return code, json.dumps(document).encode(), 0
        if found := re.match(r"/v3/(tag(?:Keys|Values|Bindings).*)$", path):
            code, document = self._tags(method, unquote(found[1]), query, body)
            return code, json.dumps(document).encode(), 0
        if path.startswith("/v3/"):
            code, document = self._folders(method, path.removeprefix("/v3/"), body)
            return code, json.dumps(document).encode(), 0
        match = re.search(r"/b/([^/]+)/o(?:/(.+))?$", path)
        if match is None:  # XML-style download: /bucket/object
            bucket, _, name = unquote(path).lstrip("/").partition("/")
            query = {**query, "alt": "media"}
        else:
            bucket, name = match[1], unquote(match[2] or "")
        if method == "POST":
            if query.get("uploadType") == "multipart":
                raw = f"Content-Type: {headers['Content-Type']}\r\n\r\n".encode() + body
                parts: Any = BytesParser().parsebytes(raw).get_payload()
                name = json.loads(parts[0].get_payload(decode=True))["name"]
                body = parts[1].get_payload(decode=True)
            else:
                name = query["name"]
            key = f"{bucket}/{name}"
            if self.fail_writes_to and self.fail_writes_to in key:
                return 403, b"{}", 0
            current = self.objects.get(key, (b"", 0))[1]
            if "ifGenerationMatch" in query and int(query["ifGenerationMatch"]) != current:
                return 412, b"{}", 0
            self._generation += 1
            self.objects[key] = (body, self._generation)
            return 200, self._meta(key), self._generation
        key = f"{bucket}/{name}"
        if not name:
            prefix = f"{bucket}/{query.get('prefix', '')}"
            items = [json.loads(self._meta(k)) for k in self.objects if k.startswith(prefix)]
            start = int(query.get("pageToken", "0"))
            reply: dict[str, Any] = {"items": items[start:][: self.page]}
            if start + self.page < len(items):
                reply["nextPageToken"] = str(start + self.page)
            return 200, json.dumps(reply).encode(), 0
        if key not in self.objects:
            return 404, b"{}", 0
        if method == "DELETE":
            del self.objects[key]
            return 204, b"", 0
        content, generation = self.objects[key]
        return 200, content if query.get("alt") == "media" else self._meta(key), generation
