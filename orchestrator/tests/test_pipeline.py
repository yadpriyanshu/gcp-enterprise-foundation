"""Plan and apply with real Terraform and policies against a local fake Cloud Storage."""

import json
import re
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from harness import INTERFACE, STATE, TEMPLATE, TOKEN, Harness, needs_tools

from foundationctl.cli import main
from foundationctl.gcs import CloudError
from foundationctl.graph import ROOTS, STAGES
from foundationctl.loading import FRAMEWORK_ROOT
from foundationctl.pipeline import APPLY_TOKEN_SECONDS, PipelineError, load_target, summary
from foundationctl.terraform import TerraformError


@needs_tools
def test_plan_then_apply_then_no_changes(h: Harness) -> None:
    planned = h.plan()
    assert planned["needs_apply"]
    assert h.gcs.objects[STATE] == h.initial[STATE]
    with pytest.raises(PipelineError, match="deploy these roots first: hierarchy"):
        h.plan("2", "org-policy")

    h.pipeline().apply(planned["manifest_sha256"], ["reviewer"])
    assert h.record("1", "started.json")["state"] == "PROVISIONING"
    assert h.record("1")["state"] == "SUCCEEDED"
    assert h.record("1")["approved_by"] == ["reviewer"]
    assert h.gcs.json(INTERFACE)["outputs"]["customer_id"] == "customer-a"

    assert not h.plan("3")["needs_apply"]
    later = h.plan("4", "org-policy")
    assert later["needs_apply"], "the next stage is unblocked"
    assert h.gcs.tokens == {f"Bearer {TOKEN}"}

    with pytest.raises(PipelineError, match="already used"):
        h.pipeline().apply(planned["manifest_sha256"], ["reviewer"])


@needs_tools
def test_token_is_never_stored(h: Harness) -> None:
    pipeline = h.pipeline()
    result = pipeline.plan()
    with zipfile.ZipFile(pipeline.work / "plan.tfplan") as archive:
        parts = [archive.read(name) for name in archive.namelist()]
    parts += [body for body, _ in h.gcs.objects.values()]
    parts += [p.read_bytes() for p in pipeline.work.rglob("*") if p.is_file()]
    parts += [summary(result).encode(), repr(pipeline).encode()]
    assert not any(TOKEN.encode() in part for part in parts)


@needs_tools
def test_older_plan_is_stale_after_another_apply(h: Harness) -> None:
    first, second = h.plan("1"), h.plan("2")
    h.pipeline("2").apply(second["manifest_sha256"], ["reviewer"])
    with pytest.raises(TerraformError):
        h.pipeline("1").apply(first["manifest_sha256"], ["reviewer"])
    assert h.record("1")["state"] == "STALE"


@needs_tools
def test_interrupted_publish_is_recovered_by_a_new_run(h: Harness) -> None:
    planned = h.plan("1")
    h.gcs.fail_writes_to = "interface.json"
    with pytest.raises(CloudError):
        h.pipeline("1").apply(planned["manifest_sha256"], ["reviewer"])
    assert h.record("1")["state"] == "FAILED"
    h.gcs.fail_writes_to = None

    again = h.plan("2")
    assert again["needs_apply"]
    h.pipeline("2").apply(again["manifest_sha256"], ["reviewer"])
    assert h.record("2")["state"] == "SUCCEEDED"
    assert INTERFACE in h.gcs.objects


@needs_tools
def test_changed_plan_is_refused_before_anything_runs(h: Harness) -> None:
    planned = h.plan()
    digest = planned["manifest_sha256"]
    base = "customer-a-stat-x1-plans/hierarchy/gh-1/"
    manifest, plan = h.gcs.objects[base + "manifest.json"], h.gcs.objects[base + "plan.tfplan"]

    def refused(match: str, digest: str = digest, **changes: Any) -> None:
        with pytest.raises(PipelineError, match=match):
            h.pipeline(**changes).apply(digest, ["reviewer"])

    h.gcs.objects[base + "plan.tfplan"] = (plan[0] + b"x", 99)
    refused("plan file is not")
    h.gcs.objects[base + "plan.tfplan"] = plan
    h.gcs.objects[base + "manifest.json"] = (manifest[0] + b" ", 99)
    refused("manifest is not")
    h.gcs.objects[base + "manifest.json"] = manifest
    refused("does not belong to this run: commit", commit="b" * 40)
    refused("too old", now=lambda: datetime.now(UTC) + timedelta(hours=25))
    refused("too old", now=lambda: datetime.now(UTC) - timedelta(hours=1))
    refused("never stored", run_id="9")
    with pytest.raises(PipelineError, match="no approver"):
        h.pipeline().apply(digest, [])
    assert not any("-records/" in key for key in h.gcs.objects)
    assert h.gcs.objects[STATE] == h.initial[STATE]


@needs_tools
@pytest.mark.parametrize(
    ("code", "message"),
    [
        ('resource "terraform_data" "x" {}', "TYPE-UNAPPROVED"),
        ('output "secret" {\n  value     = "hunter2"\n  sensitive = true\n}', "not be sensitive"),
    ],
)
def test_blocked_plans_are_not_stored(h: Harness, code: str, message: str) -> None:
    with (h.roots / "hierarchy/main.tf").open("a") as handle:
        handle.write(code)
    with pytest.raises(PipelineError, match=message) as caught:
        h.plan()
    assert "hunter2" not in str(caught.value)
    assert h.gcs.objects == h.initial


@needs_tools
def test_customer_repository_cannot_reconfigure_the_policy_check(
    h: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    (h.repo / "empty").mkdir()
    (h.repo / "conftest.toml").write_text('policy = "empty"\nignore = ".*"\nno-fail = true\n')
    monkeypatch.chdir(h.repo)
    with (h.roots / "hierarchy/main.tf").open("a") as handle:
        handle.write('resource "terraform_data" "x" {}')
    with pytest.raises(PipelineError, match="TYPE-UNAPPROVED"):
        h.plan()


@needs_tools
def test_terraform_errors_do_not_quote_values(h: Harness) -> None:
    with (h.roots / "hierarchy/main.tf").open("a") as handle:
        handle.write('output "bad" {\n  value = tonumber("hunter2")\n}')
    with pytest.raises(TerraformError, match="Invalid function argument") as caught:
        h.plan()
    assert "hunter2" not in str(caught.value)


@needs_tools
def test_missing_state_is_never_treated_as_empty(h: Harness) -> None:
    del h.gcs.objects[STATE]
    with pytest.raises(PipelineError, match="no state file"):
        h.plan()
    assert STATE not in h.gcs.objects


def test_root_must_exist_and_be_enabled(h: Harness) -> None:
    with pytest.raises(PipelineError, match="not a root"):
        load_target(h.repo, "../../etc")
    with pytest.raises(PipelineError, match="not available"):
        h.pipeline(roots=h.tmp / "none").plan()


def test_pipeline_file_must_match_the_customer(h: Harness) -> None:
    path = h.repo / "pipeline.yaml"
    path.write_text(path.read_text().replace("customer_id: customer-a", "customer_id: customer-b"))
    with pytest.raises(PipelineError, match="another customer"):
        load_target(h.repo, "hierarchy")


def test_summary_shows_deletions_first_and_cannot_break_out() -> None:
    changes = [
        {"address": "a.create", "actions": ["create"]},
        {"address": 'a.old["```"]', "actions": ["delete", "create"]},
    ]
    manifest = {"customer_id": "c", "root": "r", "deployment_id": "d", "plan_sha256": "s"}
    text = summary({"needs_apply": True, "manifest": {**manifest, "changes": changes}})
    assert "1 resources would be deleted or replaced" in text
    assert text.index("a.old") < text.index("a.create")
    assert text.count("```") == 2


def test_roots_match_bootstrap() -> None:
    text = (FRAMEWORK_ROOT / "bootstrap/main.tf").read_text()
    block = text.split("  roots = {")[1].split("}")[0]
    identities = {stage.name: stage.identity for stage in STAGES}
    expected = {root: identities[stage] for root, stage in ROOTS.items()}
    assert dict(re.findall(r'"([^"]+)"\s*=\s*"([^"]+)"', block)) == expected


@pytest.fixture
def github(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    values = {
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_RUN_ID": "1",
        "GITHUB_SHA": "a" * 40,
        "GITHUB_ACTOR": "starter",
        "FRAMEWORK_COMMIT": "f" * 40,
        "GITHUB_OUTPUT": str(tmp_path / "output"),
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    return tmp_path / "output"


def test_context_command(github: Path) -> None:
    assert main(["pipeline", "context", str(TEMPLATE), "networking/prod"]) == 0
    outputs = dict(line.split("=", 1) for line in github.read_text().splitlines())
    assert outputs["function"] == "networking"
    assert outputs["customer_approval"] == "false"
    account = "tf-apply-networking@customer-a-iden-x1.iam.gserviceaccount.com"
    assert outputs["apply_account"] == account
    assert outputs["token_lifetime"] == "3600s"  # noqa: S105 - a duration, not a secret


def test_only_clusters_get_a_long_token(github: Path) -> None:
    """A cluster can take hours to build. No other deployer may hold a token that long."""
    target = load_target(TEMPLATE, "networking/prod")
    assert target.apply_token_seconds == 3600
    assert APPLY_TOKEN_SECONDS == {"gke": 14400}
    workflow = (FRAMEWORK_ROOT / ".github/workflows/reusable-terraform-apply.yml").read_text()
    assert "access_token_lifetime: ${{ steps.context.outputs.token_lifetime }}" in workflow


def test_sources_command(github: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["pipeline", "sources", str(TEMPLATE), "networking/prod"]) == 0
    assert "uses only reviewed sources" in capsys.readouterr().out
    assert main(["pipeline", "sources", str(TEMPLATE), "../../etc"]) == 1


def test_scan_targets_name_their_function(github: Path) -> None:
    assert main(["scan", "context", str(TEMPLATE)]) == 0
    outputs = dict(line.split("=", 1) for line in github.read_text().splitlines())
    targets = json.loads(outputs["targets"])
    assert [item["root"] for item in targets] == json.loads(outputs["roots"])
    functions = {item["root"]: item["function"] for item in targets}
    assert functions["org-policy"] == "orgpolicy"
    assert functions["networking/prod"] == "networking"


@pytest.mark.parametrize(
    ("name", "value"), [("GITHUB_RUN_ATTEMPT", "2"), ("GITHUB_REF", "refs/heads/other")]
)
def test_reruns_and_other_branches_are_refused(
    github: Path, monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    assert main(["pipeline", "context", str(TEMPLATE), "hierarchy"]) == 1
    assert not github.exists()


def test_workflows_offer_every_root() -> None:
    text = (TEMPLATE / ".github/workflows/deploy.yml").read_text()
    assert re.findall(r"^          - (\S+)$", text, re.MULTILINE) == list(ROOTS)
    assert json.dumps(text).count("FRAMEWORK_COMMIT_SHA") == 2
