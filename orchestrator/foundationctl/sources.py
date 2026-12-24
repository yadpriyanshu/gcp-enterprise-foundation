"""Checks the Terraform that a pipeline is about to run, before it has any credentials.

The policy check reads the plan, which is too late for anything that runs while Terraform
plans: a provider binary, a module downloaded from elsewhere, an external program or a
provisioner. This check reads the source files instead, so that none of those can run.
"""

import re
import sys
from collections.abc import Iterator
from pathlib import Path

from foundationctl.loading import FRAMEWORK_ROOT

# The only provider any root may use, and the only registry address Terraform may install.
PROVIDER = "hashicorp/google"
PROVIDER_ADDRESS = f"registry.terraform.io/{PROVIDER}"

SOURCE = re.compile(r'^\s*source\s*=\s*"([^"]*)"', re.MULTILINE)
FORBIDDEN = {
    "provisioner": re.compile(r'^\s*provisioner\s+"', re.MULTILINE),
    "external data source": re.compile(r'^\s*data\s+"(external|http)"', re.MULTILINE),
    "provider other than google": re.compile(r'^\s*provider\s+"(?!google")', re.MULTILINE),
}
LOCK_PROVIDER = re.compile(r'^provider\s+"([^"]+)"', re.MULTILINE)

# Written for every Terraform run. Even a lock file or module that slipped through cannot
# make Terraform download anything but the Google provider from its official registry.
CLI_CONFIG = f"""provider_installation {{
  direct {{
    include = ["{PROVIDER_ADDRESS}"]
  }}
}}
"""


class SourceError(Exception):
    """The Terraform to be run contains something that could execute outside review."""


def _modules(folder: Path, allowed: Path) -> Iterator[Path]:
    """The folder and every local module it uses, each once."""
    seen: set[Path] = set()
    pending = [folder.resolve()]
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        yield current
        for file in sorted(current.glob("*.tf")):
            for source in SOURCE.findall(file.read_text(encoding="utf-8")):
                if source.startswith(("./", "../")):
                    target = (current / source).resolve()
                    if not target.is_relative_to(allowed):
                        raise SourceError(f"{file}: module {source} is outside the framework")
                    pending.append(target)


def problems(root: Path, allowed: Path = FRAMEWORK_ROOT) -> list[str]:
    """Everything in this root and its modules that could run outside review."""
    found: list[str] = []
    try:
        folders = list(_modules(root, allowed.resolve()))
    except SourceError as error:
        return [str(error)]
    for folder in folders:
        for file in sorted(folder.glob("*.tf")):
            text = file.read_text(encoding="utf-8")
            name = file.relative_to(allowed.resolve()) if file.is_relative_to(allowed) else file
            for source in SOURCE.findall(text):
                if not source.startswith(("./", "../")) and source != PROVIDER:
                    found.append(f"{name}: source {source!r} is neither local nor {PROVIDER}")
            found += [f"{name}: {what}" for what, rule in FORBIDDEN.items() if rule.search(text)]
    lock = root / ".terraform.lock.hcl"
    if lock.is_file():
        for address in LOCK_PROVIDER.findall(lock.read_text(encoding="utf-8")):
            if address != PROVIDER_ADDRESS:
                found.append(f"{lock.name}: provider {address} is not allowed")
    return found


def check(root: Path) -> None:
    if found := problems(root):
        raise SourceError("Terraform sources are not allowed:\n" + "\n".join(found))


def main(argv: list[str] | None = None) -> int:
    """Check every root and bootstrap. Used by CI for the framework itself."""
    del argv
    roots = [FRAMEWORK_ROOT / "bootstrap"]
    roots += sorted(p.parent for p in (FRAMEWORK_ROOT / "roots").rglob("versions.tf"))
    found = [problem for root in roots for problem in problems(root)]
    print("\n".join(found) or f"{len(roots)} roots use only reviewed sources")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
