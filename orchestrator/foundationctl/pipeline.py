"""Plan and apply one root. Called by the reusable workflows, never by hand.

Rules: only the reviewed plan is applied, one plan is applied at most once, and any
check that cannot be completed stops the run.
"""

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from foundationctl import __version__
from foundationctl.drift import classify, drift_result
from foundationctl.gcs import AlreadyExistsError, CloudError, Storage
from foundationctl.graph import graph_for, roots_for
from foundationctl.issues import Issue
from foundationctl.loading import FRAMEWORK_ROOT, load_yaml, schema_issues
from foundationctl.models import CustomerFoundation
from foundationctl.terraform import Terraform, TerraformError, policy_failures
from foundationctl.validation import validate_customer, validate_exceptions

MAX_PLAN_AGE = timedelta(hours=24)
# Applies sign in for one hour. Changes to node pools routinely take longer, so the gke
# deployer, and only it, may hold a token for four hours. The org-policy root allows that
# one account to exceed one hour, and the apply job's timeout is set to match.
APPLY_TOKEN_SECONDS = {"gke": 14400}
DEFAULT_APPLY_TOKEN_SECONDS = 3600
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


class PipelineError(Exception):
    """The run must stop. The message is safe to show in a job log."""


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Run:
    """Facts about this GitHub run, taken from GitHub and not from workflow inputs."""

    run_id: str
    commit: str
    framework_commit: str
    actor: str


@dataclass(frozen=True)
class Target:
    """One root of one customer, with names derived from the bootstrap result."""

    config: CustomerFoundation
    root: str
    function: str
    provider: str
    identity_project: str
    state_project: str
    folder: Path

    @property
    def customer_id(self) -> str:
        return self.config.metadata.customer_id

    @property
    def customer_file(self) -> Path:
        return self.folder / "customer.yaml"

    @property
    def exceptions_file(self) -> Path:
        return self.folder / "exceptions.yaml"

    def bucket(self, kind: str) -> str:
        return f"{self.state_project}-{kind}"

    def account(self, phase: str) -> str:
        return self.email(f"tf-{phase}-{self.function}")

    @property
    def apply_token_seconds(self) -> int:
        return APPLY_TOKEN_SECONDS.get(self.function, DEFAULT_APPLY_TOKEN_SECONDS)

    def email(self, name: str) -> str:
        return f"{name}@{self.identity_project}.iam.gserviceaccount.com"


def load_target(folder: Path, root: str, *, scan: bool = False) -> Target:
    """Names for one root, or for the whole customer when a scan names no root."""
    config, issues = validate_customer(load_yaml(folder / "customer.yaml"))
    excepted = validate_exceptions(load_yaml(folder / "exceptions.yaml"), _now().date())
    # An expired exception blocks deployments. It must not also switch the scans off, which
    # report it instead.
    issues += [item for item in excepted if not (scan and item.code == "EXCEPTION_EXPIRED")]
    pipeline = load_yaml(folder / "pipeline.yaml")
    issues += schema_issues("pipeline", pipeline)
    if config and not issues and pipeline["customer_id"] != config.metadata.customer_id:
        issues.append(Issue("CUSTOMER", "customer_id", "pipeline.yaml is for another customer"))
    if issues or config is None:
        raise PipelineError("invalid configuration:\n" + "\n".join(map(str, issues)))

    function = "verifier"
    if root or not scan:
        stage = graph_for(config).stages.get(roots_for(config).get(root, ""))
        if stage is None or stage.identity is None:
            raise PipelineError(f"{root} is not a root this customer uses")
        function = stage.identity
    return Target(
        config=config,
        root=root,
        function=function,
        provider=pipeline["workload_identity_provider"],
        identity_project=pipeline["identity_project_id"],
        state_project=pipeline["state_project_id"],
        folder=folder,
    )


@dataclass(frozen=True)
class Pipeline:
    target: Target
    run: Run
    storage: Storage
    work: Path
    roots: Path = FRAMEWORK_ROOT / "roots"
    terraform_env: dict[str, str] = field(default_factory=dict)
    now: Callable[[], datetime] = _now
    # How long a drift scan waits for a deployment of the same root to finish.
    waits: tuple[float, ...] = (120, 240)

    @property
    def deployment_id(self) -> str:
        return f"gh-{self.run.run_id}"

    def _object(self, name: str) -> str:
        return f"{self.target.root}/{self.deployment_id}/{name}"

    def _terraform(self) -> Terraform:
        folder = self.roots / self.target.root
        if not (folder / "main.tf").is_file():
            raise PipelineError(f"{self.target.root} is not available in framework {__version__}")
        state = f"{self.target.root}/default.tfstate"
        if self.storage.read(self.target.bucket("state"), state) is None:
            # Terraform would try to create it, which the plan account may not do. It could
            # also mean lost state, and planning from nothing would duplicate everything.
            raise PipelineError(f"{self.target.root} has no state file; see bootstrap/README.md")
        terraform = Terraform(folder, self.work, self.storage.token, self.terraform_env)
        terraform.init(self.target.bucket("state"), self.target.root)
        return terraform

    def _interface(self, root: str) -> dict[str, Any] | None:
        body = self.storage.read(self.target.bucket("interfaces"), f"{root}/interface.json")
        if body is None:
            return None
        document: dict[str, Any] = json.loads(body)
        if (
            schema_issues("interface", document)
            or document["customer_id"] != self.target.customer_id
            or document["root"] != root
        ):
            raise PipelineError(f"the published interface of {root} is invalid")
        return document

    def _prerequisites(self) -> dict[str, Any]:
        """Outputs of every earlier root. A missing one means its stage has not succeeded."""
        roots = roots_for(self.target.config)
        earlier = graph_for(self.target.config).upstream(roots[self.target.root])
        found = {root: self._interface(root) for root, stage in roots.items() if stage in earlier}
        if missing := sorted(root for root, document in found.items() if document is None):
            raise PipelineError(f"deploy these roots first: {', '.join(missing)}")
        return {root: document["outputs"] for root, document in found.items() if document}

    def _check_policies(self, document: dict[str, Any]) -> None:
        path = self.work / "plan.json"
        path.write_text(json.dumps(document))
        target = self.target
        if failures := policy_failures(path, target.customer_file, target.exceptions_file):
            raise PipelineError("blocked by policy:\n" + "\n".join(failures))

    def _inputs(self) -> Path:
        inputs = {
            "customer": self.target.config.model_dump(mode="json", by_alias=True),
            "exceptions": load_yaml(self.target.exceptions_file)["exceptions"],
            "interfaces": self._prerequisites(),
            "identity_project_id": self.target.identity_project,
        }
        variables = self.work / "inputs.tfvars.json"
        variables.write_text(json.dumps(inputs))
        return variables

    def _state_mark(self) -> tuple[bytes | None, bytes | None]:
        """Changes whenever a deployment of this root starts, saves or ends."""
        bucket, root = self.target.bucket("state"), self.target.root
        lock = self.storage.read(bucket, f"{root}/default.tflock")
        return lock, self.storage.read(bucket, f"{root}/default.tfstate")

    def drift(self) -> dict[str, Any]:
        """Compare the deployed root with Google Cloud. Changes nothing and offers no plan."""
        before = self._state_mark()
        published = self._interface(self.target.root)
        # Resources without published outputs mean a deployment that failed part way. Those
        # resources exist, so they are checked like any others.
        if published is None and before[1] and not json.loads(before[1])["resources"]:
            return drift_result(self.target.root, "NOT_DEPLOYED")
        variables, saved = self._inputs(), self.work / "drift.tfplan"
        terraform = self._terraform()
        for wait in (*self.waits, None):
            before = self._state_mark()
            if before[0] is None:
                terraform.plan(variables, saved)
                if self._state_mark() == before:
                    break
            if wait is None:
                raise PipelineError("a deployment of this root is running, or left a lock behind")
            time.sleep(wait)

        document = terraform.show(saved)
        drifted, pending = classify(document)
        path = self.work / "plan.json"
        path.write_text(json.dumps(document))
        policy = policy_failures(path, self.target.customer_file, self.target.exceptions_file)
        if drifted or pending or policy:
            # Values stay in the customer's bucket. Without a plan file or a manifest, nothing
            # stored here can be applied.
            self.storage.write(
                self.target.bucket("plans"), self._object("drift.json"), path.read_bytes()
            )
        # The rules also judge changes that nobody has deployed yet. Those are not a fault of
        # what is running.
        broken = drifted or (policy and not pending)
        status = "DRIFTED" if broken else "PENDING" if pending else "CLEAN"
        return drift_result(self.target.root, status, drifted, pending, policy)

    def plan(self) -> dict[str, Any]:
        """Create, check and store a plan. Returns the summary shown to the reviewer."""
        variables = self._inputs()
        saved = self.work / "plan.tfplan"

        terraform = self._terraform()
        changed = terraform.plan(variables, saved)
        document = terraform.show(saved)
        outputs = document.get("planned_values", {}).get("outputs", {})
        if secret := sorted(name for name, value in outputs.items() if value.get("sensitive")):
            raise PipelineError(f"outputs are published, so must not be sensitive: {secret}")
        self._check_policies(document)

        # A run can stop after applying but before publishing. Without this comparison the
        # next plan would show no changes and later stages would stay blocked for good.
        published = self._interface(self.target.root)
        values = {name: output.get("value") for name, output in outputs.items()}
        needs_apply = changed or published is None or published["outputs"] != values

        changes = [
            {"address": change["address"], "actions": change["change"]["actions"]}
            for change in document.get("resource_changes", [])
            if change["change"]["actions"] not in (["no-op"], ["read"])
        ]
        body = saved.read_bytes()
        manifest = {
            "schema_version": "1.0",
            "deployment_id": self.deployment_id,
            "customer_id": self.target.customer_id,
            "root": self.target.root,
            "commit": self.run.commit,
            "framework_commit": self.run.framework_commit,
            "framework_version": __version__,
            "requested_by": self.run.actor,
            "created_at": self.now().strftime(TIME_FORMAT),
            "plan_sha256": hashlib.sha256(body).hexdigest(),
            "changes": changes,
        }
        encoded = json.dumps(manifest, sort_keys=True).encode()
        if needs_apply:
            bucket = self.target.bucket("plans")
            self.storage.write(bucket, self._object("plan.tfplan"), body)
            self.storage.write(
                bucket, self._object("plan.json"), (self.work / "plan.json").read_bytes()
            )
            self.storage.write(bucket, self._object("manifest.json"), encoded)
        return {
            "needs_apply": needs_apply,
            "manifest_sha256": hashlib.sha256(encoded).hexdigest(),
            "manifest": manifest,
        }

    def _reviewed_plan(self, manifest_sha256: str) -> tuple[dict[str, Any], Path]:
        """Fetch the plan and prove it is the one this run created and the reviewer saw."""
        bucket = self.target.bucket("plans")
        encoded = self.storage.read(bucket, self._object("manifest.json"))
        body = self.storage.read(bucket, self._object("plan.tfplan"))
        if encoded is None or body is None:
            raise PipelineError("the plan has expired or was never stored; start a new run")
        # The digest travels through GitHub, so replacing files in the bucket is not enough.
        if hashlib.sha256(encoded).hexdigest() != manifest_sha256:
            raise PipelineError("the plan manifest is not the one that was reviewed")
        manifest: dict[str, Any] = json.loads(encoded)
        if hashlib.sha256(body).hexdigest() != manifest["plan_sha256"]:
            raise PipelineError("the plan file is not the one that was reviewed")
        expected = {
            "deployment_id": self.deployment_id,
            "customer_id": self.target.customer_id,
            "root": self.target.root,
            "commit": self.run.commit,
            "framework_commit": self.run.framework_commit,
        }
        if wrong := sorted(key for key, value in expected.items() if manifest[key] != value):
            raise PipelineError(f"the plan does not belong to this run: {', '.join(wrong)}")
        created = datetime.strptime(manifest["created_at"], TIME_FORMAT).replace(tzinfo=UTC)
        if not timedelta(0) <= self.now() - created <= MAX_PLAN_AGE:
            raise PipelineError("the plan is too old; start a new run")
        saved = self.work / "plan.tfplan"
        saved.write_bytes(body)
        return manifest, saved

    def _record(self, name: str, state: str, base: dict[str, Any], error: str = "") -> None:
        record = {**base, "state": state, "recorded_at": self.now().strftime(TIME_FORMAT)}
        if error:
            record["error"] = error
        if schema_issues("record", record):
            raise PipelineError("the deployment record is invalid")
        body = json.dumps(record, indent=2, sort_keys=True).encode()
        self.storage.write(self.target.bucket("records"), self._object(name), body)

    def apply(self, manifest_sha256: str, approved_by: list[str]) -> None:
        if not approved_by:
            raise PipelineError("no approver was recorded")
        manifest, saved = self._reviewed_plan(manifest_sha256)
        terraform = self._terraform()
        document = terraform.show(saved)
        # Checked again because an exception may have expired while waiting for approval.
        self._check_policies(document)
        variables = self.work / "inputs.tfvars.json"
        variables.write_text(
            json.dumps({name: item["value"] for name, item in document["variables"].items()})
        )

        base = {**manifest, "approved_by": approved_by, "github_run_id": self.run.run_id}
        try:
            # Creating this record claims the plan. It fails if the plan was used before.
            self._record("started.json", "PROVISIONING", base)
        except AlreadyExistsError:
            raise PipelineError("this plan was already used; start a new run") from None

        try:
            terraform.apply(saved)
            if terraform.plan(variables):
                raise PipelineError("applied, but a new plan still shows changes")
            self._publish(terraform)
        except (TerraformError, CloudError, PipelineError) as error:
            stale = isinstance(error, TerraformError) and error.stale
            self._record("result.json", "STALE" if stale else "FAILED", base, str(error)[:2000])
            raise
        self._record("result.json", "SUCCEEDED", base)

    def _publish(self, terraform: Terraform) -> None:
        document = {
            "schema_version": "1.0",
            "customer_id": self.target.customer_id,
            "root": self.target.root,
            "deployment_id": self.deployment_id,
            "commit": self.run.commit,
            "published_at": self.now().strftime(TIME_FORMAT),
            "outputs": {name: item["value"] for name, item in terraform.outputs().items()},
        }
        if schema_issues("interface", document):
            raise PipelineError("the outputs do not form a valid interface")
        self.storage.write(
            self.target.bucket("interfaces"),
            f"{self.target.root}/interface.json",
            json.dumps(document, indent=2, sort_keys=True).encode(),
            overwrite=True,
        )


def summary(result: dict[str, Any]) -> str:
    """What the reviewer sees on GitHub: addresses and actions, never attribute values."""
    manifest = result["manifest"]
    lines = [
        f"## {manifest['customer_id']}: {manifest['root']}",
        "",
        f"Deployment `{manifest['deployment_id']}`, plan SHA-256 `{manifest['plan_sha256']}`",
        "",
    ]
    changes = manifest["changes"]
    if not result["needs_apply"]:
        return "\n".join([*lines, "No changes. Nothing to approve.", ""])
    removals = [change for change in changes if "delete" in change["actions"]]
    if removals:
        lines += [f"> **Warning:** {len(removals)} resources would be deleted or replaced.", ""]
    lines += [f"{len(changes)} resource changes:", "", "```text"]
    # Deletions come first so that a long list cannot hide them.
    for change in [*removals, *(change for change in changes if change not in removals)]:
        address = change["address"].replace("`", "'").replace("\n", " ")
        lines.append(f"{'/'.join(change['actions']):<14} {address}")
    lines += ["```", "", "Attribute values are in the customer's plans bucket.", ""]
    return "\n".join(lines)
