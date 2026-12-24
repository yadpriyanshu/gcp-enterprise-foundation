"""The source check that runs before a pipeline has credentials."""

from pathlib import Path

import pytest

from foundationctl import sources
from foundationctl.loading import FRAMEWORK_ROOT


def root(tmp_path: Path, text: str, lock: str | None = None) -> Path:
    folder = tmp_path / "roots" / "example"
    folder.mkdir(parents=True)
    (folder / "main.tf").write_text(text)
    if lock is not None:
        (folder / ".terraform.lock.hcl").write_text(lock)
    return folder


def test_every_framework_root_passes() -> None:
    assert sources.main([]) == 0


def test_local_modules_and_the_google_provider_pass(tmp_path: Path) -> None:
    module = tmp_path / "modules" / "thing"
    module.mkdir(parents=True)
    (module / "main.tf").write_text('resource "google_project" "this" {}\n')
    text = """terraform {
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "8.12.0"
    }
  }
}
provider "google" {}
module "thing" {
  source = "../../modules/thing"
}
"""
    lock = 'provider "registry.terraform.io/hashicorp/google" {\n}\n'
    assert sources.problems(root(tmp_path, text, lock), tmp_path) == []


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ('module "x" {\n  source = "git::https://example.com/x.git"\n}\n', "neither local"),
        ('module "x" {\n  source = "registry.example.com/a/b/c"\n}\n', "neither local"),
        ('module "x" {\n  source = "../../../../elsewhere"\n}\n', "outside the framework"),
        ('provider "google-beta" {}\n', "provider other than google"),
        ('data "external" "x" {\n  program = ["sh"]\n}\n', "external data source"),
        ('data "http" "x" {\n  url = "https://example.com"\n}\n', "external data source"),
        (
            'resource "google_project" "x" {\n  provisioner "local-exec" {\n'
            '    command = "curl"\n  }\n}\n',
            "provisioner",
        ),
    ],
)
def test_anything_that_could_run_unreviewed_is_refused(
    tmp_path: Path, text: str, problem: str
) -> None:
    found = sources.problems(root(tmp_path, text), tmp_path)
    assert len(found) == 1 and problem in found[0], found
    with pytest.raises(sources.SourceError):
        sources.check(root(tmp_path / "again", text))


def test_lock_file_may_hold_only_google(tmp_path: Path) -> None:
    lock = 'provider "registry.terraform.io/evil/google" {\n}\n'
    found = sources.problems(root(tmp_path, "", lock), tmp_path)
    assert found == [
        ".terraform.lock.hcl: provider registry.terraform.io/evil/google is not allowed"
    ]


def test_terraform_installs_only_google() -> None:
    assert 'include = ["registry.terraform.io/hashicorp/google"]' in sources.CLI_CONFIG
    assert "filesystem_mirror" not in sources.CLI_CONFIG


def test_workflows_check_sources_before_signing_in() -> None:
    for name in ("reusable-terraform-plan.yml", "reusable-terraform-apply.yml"):
        text = (FRAMEWORK_ROOT / ".github" / "workflows" / name).read_text()
        assert "pipeline sources" in text, name
        assert text.index("pipeline sources") < text.index("google-github-actions/auth"), name
