"""Runs Terraform and the policies without letting plan values reach the job log."""

import json
import os
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from foundationctl.loading import FRAMEWORK_ROOT
from foundationctl.sources import CLI_CONFIG

# Terraform and provider settings from the job environment, such as TF_LOG or
# TF_CLI_ARGS, are deliberately not passed on.
INHERITED = ("PATH", "HOME", "TMPDIR", "SSL_CERT_FILE", "HTTPS_PROXY", "NO_PROXY")
STALE = "Saved plan is stale"


class TerraformError(Exception):
    def __init__(self, action: str, problems: Sequence[str]) -> None:
        self.stale = any(STALE in problem for problem in problems)
        super().__init__(f"terraform {action} failed: " + ("; ".join(problems) or "no details"))


def base_env() -> dict[str, str]:
    return {name: os.environ[name] for name in INHERITED if name in os.environ}


def _problems(output: str) -> list[str]:
    """First line of each error. Details can quote configuration values, so they are dropped."""
    found = []
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        diagnostic = event.get("diagnostic") or {}
        if diagnostic.get("severity") == "error":
            where = f"{diagnostic['address']}: " if diagnostic.get("address") else ""
            found.append(where + diagnostic.get("summary", "").split("\n")[0][:300])
    return found


@dataclass(frozen=True)
class Terraform:
    root: Path
    work: Path
    token: str = field(repr=False)
    extra_env: Mapping[str, str] = field(default_factory=dict)
    binary: Path = FRAMEWORK_ROOT / ".tools" / "bin" / "terraform"

    def _run(self, action: str, *args: str, ok: Sequence[int] = (0,)) -> tuple[int, str]:
        cli_config = self.work / "terraform.rc"
        if not cli_config.exists():
            self.work.mkdir(parents=True, exist_ok=True)
            cli_config.write_text(CLI_CONFIG, encoding="utf-8")
        env = {
            **base_env(),
            # The identity comes only from the job. It must never appear in configuration
            # or arguments, because Terraform would then store it in the saved plan.
            "GOOGLE_OAUTH_ACCESS_TOKEN": self.token,
            "TF_DATA_DIR": str(self.work / "data"),
            "TF_IN_AUTOMATION": "1",
            "TF_INPUT": "0",
            "CHECKPOINT_DISABLE": "1",
            # Only the Google provider can be installed, whatever the configuration asks for.
            "TF_CLI_CONFIG_FILE": str(cli_config),
            **self.extra_env,
        }
        command = [str(self.binary), f"-chdir={self.root}", action, *args]
        done = subprocess.run(command, env=env, capture_output=True, text=True, check=False)  # noqa: S603
        if done.returncode not in ok:
            raise TerraformError(action, _problems(done.stdout))
        return done.returncode, done.stdout

    def init(self, bucket: str, prefix: str) -> None:
        self._run(
            "init",
            "-json",
            "-lockfile=readonly",
            f"-backend-config=bucket={bucket}",
            f"-backend-config=prefix={prefix}",
        )

    def plan(self, variables: Path, out: Path | None = None) -> bool:
        """Plan without a lock, which would need write access. True if anything would change."""
        args = ["-json", "-lock=false", "-detailed-exitcode", f"-var-file={variables}"]
        if out:
            args.append(f"-out={out}")
        return self._run("plan", *args, ok=(0, 2))[0] == 2

    def show(self, plan: Path) -> dict[str, Any]:
        document: dict[str, Any] = json.loads(self._run("show", "-json", str(plan))[1])
        return document

    def apply(self, plan: Path) -> None:
        self._run("apply", "-json", "-lock-timeout=120s", str(plan))

    def outputs(self) -> dict[str, Any]:
        document: dict[str, Any] = json.loads(self._run("output", "-json")[1])
        return document


def policy_failures(plan_json: Path, customer: Path, exceptions: Path) -> list[str]:
    """Policy findings. The policy process never receives the cloud token."""
    command = [str(FRAMEWORK_ROOT / "scripts" / "check-plan.sh")]
    command += [str(path) for path in (plan_json, customer, exceptions)]
    done = subprocess.run(command, env=base_env(), capture_output=True, text=True, check=False)  # noqa: S603
    if done.returncode == 0:
        return []
    found = [
        line.split(" - ", 3)[-1] for line in done.stdout.splitlines() if line.startswith("FAIL")
    ]
    return found or ["the policy check could not run"]
