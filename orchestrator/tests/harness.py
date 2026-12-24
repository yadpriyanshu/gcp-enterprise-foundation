"""Runs the real pipeline, Terraform and policies against the local fake Google Cloud."""

import json
import os
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml
from fake_gcp import FakeGcp

from foundationctl.gcs import Storage
from foundationctl.graph import ROOTS
from foundationctl.loading import FRAMEWORK_ROOT
from foundationctl.pipeline import Pipeline, Run, load_target

TEMPLATE = FRAMEWORK_ROOT / "templates" / "customer-repo"
PROVIDERS = FRAMEWORK_ROOT / ".tools" / "test-providers"
STATE = "customer-a-stat-x1-state/hierarchy/default.tfstate"
INTERFACE = "customer-a-stat-x1-interfaces/hierarchy/interface.json"
TOKEN = "test-token-that-must-not-leak"  # noqa: S105

needs_tools = pytest.mark.skipif(
    not (PROVIDERS / ".lock-hash").exists() and "CI" not in os.environ,
    reason="use make python",
)


class Harness:
    def __init__(self, tmp: Path, gcs: FakeGcp, roots: Path) -> None:
        self.tmp, self.gcs, self.count = tmp, gcs, 0
        self.repo = tmp / "repo"
        shutil.copytree(TEMPLATE, self.repo)
        self.roots = roots
        for root in ROOTS:
            state = {"version": 4, "terraform_version": "1.17.3", "serial": 1, "lineage": root}
            state |= {"outputs": {}, "resources": [], "check_results": None}
            key = f"customer-a-stat-x1-state/{root}/default.tfstate"
            gcs.objects[key] = (json.dumps(state).encode(), 1)
        self.initial = dict(gcs.objects)
        # Only the local provider copy may be used, so a test can never reach a registry.
        self.cli_config = tmp / "terraform.rc"
        self.cli_config.write_text(
            f'provider_installation {{\n  filesystem_mirror {{ path = "{PROVIDERS}" }}\n}}\n'
        )

    def pipeline(self, run_id: str = "1", root: str = "hierarchy", **changes: Any) -> Pipeline:
        self.count += 1
        work = self.tmp / f"work{self.count}"
        work.mkdir()
        run = Run(run_id, changes.pop("commit", "a" * 40), "f" * 40, "starter")
        endpoint = f"{self.gcs.url}/storage/v1/"
        made = Pipeline(
            target=load_target(self.repo, root),
            run=run,
            storage=Storage(TOKEN, self.gcs.url, attempts=1),
            work=work,
            roots=self.roots,
            terraform_env={
                "GOOGLE_BACKEND_STORAGE_CUSTOM_ENDPOINT": endpoint,
                "GOOGLE_CLOUD_BILLING_CUSTOM_ENDPOINT": f"{self.gcs.url}/billing/v1/",
                "GOOGLE_ARTIFACT_REGISTRY_CUSTOM_ENDPOINT": f"{self.gcs.url}/artifactregistry/v1/",
                "GOOGLE_BIG_QUERY_CUSTOM_ENDPOINT": f"{self.gcs.url}/bigquery/v2/",
                "GOOGLE_BILLING_BUDGETS_CUSTOM_ENDPOINT": f"{self.gcs.url}/budgets/v1/",
                "GOOGLE_PUBSUB_CUSTOM_ENDPOINT": f"{self.gcs.url}/pubsub/v1/",
                "GOOGLE_SECRET_MANAGER_CUSTOM_ENDPOINT": f"{self.gcs.url}/secretmanager/v1/",
                "GOOGLE_SECURITY_CENTER_V2_CUSTOM_ENDPOINT": f"{self.gcs.url}/scc/v2/",
                "GOOGLE_DNS_CUSTOM_ENDPOINT": f"{self.gcs.url}/dns/v1/",
                "GOOGLE_KMS_CUSTOM_ENDPOINT": f"{self.gcs.url}/kms/v1/",
                "GOOGLE_LOGGING_CUSTOM_ENDPOINT": f"{self.gcs.url}/logging/v2/",
                "GOOGLE_MONITORING_CUSTOM_ENDPOINT": f"{self.gcs.url}/monitoring/",
                "GOOGLE_CONTAINER_CUSTOM_ENDPOINT": f"{self.gcs.url}/container/v1/",
                "GOOGLE_BINARY_AUTHORIZATION_CUSTOM_ENDPOINT": (
                    f"{self.gcs.url}/binaryauthorization/v1/"
                ),
                "GOOGLE_GKE_BACKUP_CUSTOM_ENDPOINT": f"{self.gcs.url}/gkebackup/v1/",
                "GOOGLE_WORKLOAD_IDENTITY_CUSTOM_ENDPOINT": (
                    f"{self.gcs.url}/workloadidentity/v1/"
                ),
                "GOOGLE_IAM_BETA_CUSTOM_ENDPOINT": f"{self.gcs.url}/iam/v1/",
                "GOOGLE_COMPUTE_CUSTOM_ENDPOINT": f"{self.gcs.url}/compute/v1/",
                "GOOGLE_SERVICE_USAGE_CUSTOM_ENDPOINT": f"{self.gcs.url}/serviceusage/v1/",
                "GOOGLE_ORG_POLICY_CUSTOM_ENDPOINT": f"{self.gcs.url}/v2/",
                "GOOGLE_RESOURCE_MANAGER_CUSTOM_ENDPOINT": f"{self.gcs.url}/v1/",
                "GOOGLE_RESOURCE_MANAGER_V3_CUSTOM_ENDPOINT": f"{self.gcs.url}/v3/",
                "GOOGLE_TAGS_CUSTOM_ENDPOINT": f"{self.gcs.url}/v3/",
                # Anything not redirected above would go to this closed port.
                "HTTPS_PROXY": "http://127.0.0.1:9",
                "TF_CLI_CONFIG_FILE": str(self.cli_config),
            },
        )
        return replace(made, **changes)

    def plan(self, run_id: str = "1", root: str = "hierarchy") -> dict[str, Any]:
        """Plan as the plan account, which may not write state."""
        self.gcs.fail_writes_to = "-state/"
        try:
            return self.pipeline(run_id, root).plan()
        finally:
            self.gcs.fail_writes_to = None

    def deploy(self, run_id: str, root: str = "hierarchy") -> dict[str, Any]:
        planned = self.plan(run_id, root)
        self.pipeline(run_id, root).apply(planned["manifest_sha256"], ["reviewer"])
        assert self.record(run_id, root=root)["state"] == "SUCCEEDED"
        return planned

    def publish(self, root: str, outputs: dict[str, Any]) -> None:
        """Pretend that an earlier root has succeeded."""
        interface = {
            "schema_version": "1.0",
            "customer_id": "customer-a",
            "root": root,
            "deployment_id": "gh-0",
            "commit": "a" * 40,
            "published_at": "2026-12-23T00:00:00Z",
            "outputs": outputs,
        }
        key = f"customer-a-stat-x1-interfaces/{root}/interface.json"
        self.gcs.objects[key] = (json.dumps(interface).encode(), 1)

    def configure(self, section: str, value: dict[str, Any]) -> None:
        """Merge a value into one section of customer.yaml."""
        path = self.repo / "customer.yaml"
        document = yaml.safe_load(path.read_text())
        document["spec"][section] = document["spec"].get(section, {}) | value
        # The round trip removes shared objects, which YAML would write as aliases.
        path.write_text(yaml.safe_dump(json.loads(json.dumps(document))))

    def record(self, run_id: str, name: str = "result.json", root: str = "hierarchy") -> Any:
        return self.gcs.json(f"customer-a-stat-x1-records/{root}/gh-{run_id}/{name}")
