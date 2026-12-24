"""The list of customers: one small file each, in a private repository of its own."""

from pathlib import Path
from typing import Any

from foundationctl.issues import Issue
from foundationctl.loading import LoadError, load_yaml, schema_issues

Entry = dict[str, Any]

# The customer lifecycle in docs/architecture/07-orchestration.md.
NEXT = {
    "REGISTERED": {"VALIDATED"},
    "VALIDATED": {"BOOTSTRAPPED"},
    "BOOTSTRAPPED": {"ONBOARDING"},
    "ONBOARDING": {"ACTIVE"},
    "ACTIVE": {"SUSPENDED", "DECOMMISSIONING"},
    "SUSPENDED": {"ACTIVE", "DECOMMISSIONING"},
    "DECOMMISSIONING": {"DECOMMISSIONED"},
    "DECOMMISSIONED": set(),
}
PERMANENT = ("customer_id", "repository_id", "owner_id")


def load_registry(folder: Path) -> tuple[dict[str, Entry], list[Issue]]:
    """Every valid entry by customer ID, and what is wrong with the others."""
    entries: dict[str, Entry] = {}
    issues: list[Issue] = []
    owners: dict[str, str] = {}
    for path in sorted((folder / "customers").iterdir()):
        name = path.name
        if path.suffix != ".yaml" or not path.is_file() or path.is_symlink():
            if name != ".gitkeep":
                issues.append(Issue("REGISTRY", name, "only <customer_id>.yaml files belong here"))
            continue
        try:
            entry = load_yaml(path)
        except LoadError:
            issues.append(Issue("REGISTRY", name, "is not valid YAML"))
            continue
        if found := schema_issues("registry", entry):
            issues += [Issue(i.code, f"{name}: {i.path}", i.message) for i in found]
            continue
        if entry["customer_id"] != path.stem:
            issues.append(Issue("REGISTRY", name, "the file must be named after its customer_id"))
        # One repository serves one customer. Two entries would share trust and state.
        for key in (str(entry["repository_id"]), entry["repository"].casefold()):
            if owners.setdefault(key, path.stem) != path.stem:
                text = f"has the same repository as {owners[key]}"
                issues.append(Issue("REGISTRY", name, text))
                break
        entries[path.stem] = entry
    return entries, issues


def change_issues(before: dict[str, Entry], after: dict[str, Entry]) -> list[Issue]:
    """Rules for a pull request: nobody disappears, IDs stay, and states follow the lifecycle."""
    issues = []
    for key, old in before.items():
        new = after.get(key)
        if new is None:
            text = "an entry is kept forever; set its state to DECOMMISSIONED instead"
            issues.append(Issue("REGISTRY", key, text))
            continue
        issues += [
            Issue("REGISTRY", f"{key}: {name}", "can never change")
            for name in PERMANENT
            if new[name] != old[name]
        ]
        if new["state"] != old["state"] and new["state"] not in NEXT[old["state"]]:
            text = f"cannot go from {old['state']} to {new['state']}"
            issues.append(Issue("REGISTRY", f"{key}: state", text))
    issues += [
        Issue("REGISTRY", f"{key}: state", "a new customer starts as REGISTERED")
        for key, new in after.items()
        if key not in before and new["state"] != "REGISTERED"
    ]
    return issues
