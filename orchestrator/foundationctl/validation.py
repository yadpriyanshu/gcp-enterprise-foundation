"""Offline validation: structure, meaning and safety. Live GCP checks are not implemented yet."""

import re
from collections.abc import Iterator
from datetime import date, timedelta
from ipaddress import IPv4Network
from itertools import combinations
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from foundationctl import __version__
from foundationctl.issues import Issue
from foundationctl.loading import FRAMEWORK_ROOT, load_yaml, schema_issues
from foundationctl.models import (
    AdditionalProject,
    CustomerFoundation,
    Environment,
    SecurityExceptions,
)

MAX_PROJECT_ID = 30
# Used by roots/projects, or by bootstrap for its state and identity projects.
RESERVED_PROJECTS = {
    *("logs", "sec", "kms", "fin", "netp", "netn", "gkep", "gken", "bkup"),
    *("stat", "iden"),
}
MAX_EXCEPTION_DAYS = 90
# GKE spreads nodes over three zones and gives each node 256 pod addresses. GCP keeps four
# addresses of a subnet for itself, and the control plane uses one more.
ZONES = 3
ADDRESSES_PER_NODE = 256
RESERVED_ADDRESSES = 5
# Single regions where Google can write billing data. Its multi-regions EU and US are left out,
# because the organization policy allows only the customer's regions. Source:
# https://docs.cloud.google.com/billing/docs/how-to/export-data-bigquery
BILLING_EXPORT_REGIONS = frozenset(
    [
        "northamerica-northeast1",
        "southamerica-east1",
        "us-central1",
        "us-east1",
        "us-east4",
        "us-west1",
        "us-west2",
        "us-west3",
        "us-west4",
        "asia-east1",
        "asia-east2",
        "asia-northeast1",
        "asia-northeast2",
        "asia-northeast3",
        "asia-south1",
        "asia-southeast1",
        "asia-southeast2",
        "australia-southeast1",
        "europe-central2",
        "europe-north1",
        "europe-west1",
        "europe-west2",
        "europe-west3",
        "europe-west4",
        "europe-west6",
        "me-central1",
        "me-central2",
        "me-west1",
    ]
)
# How much work a customer accepts to lose, in minutes. Google keeps at most 360 backups per plan
# at that interval. modules/backup-dr/gke and policies/backup hold the same targets.
BACKUP_TARGETS = {"STANDARD": 1440, "BUSINESS": 240, "CRITICAL": 60}
MAX_BACKUPS = 360
DOCKER_RANGE = IPv4Network("172.17.0.0/16")
PRIVATE_RANGES = tuple(
    IPv4Network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")
)
_CREDENTIAL = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY"
    r"|\bAIza[0-9A-Za-z_-]{30,}"
    r"|\bya29\.[0-9A-Za-z_-]{20,}"
    r"|\bgh[pousr]_[0-9A-Za-z]{30,}"
    r"|\bgithub_pat_[0-9A-Za-z_]{30,}"
    r"|\bGOCSPX-[0-9A-Za-z_-]{20,}"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\beyJ[0-9A-Za-z_-]{10,}\.eyJ[0-9A-Za-z_-]{10,}\."
    r"|(?i:\b(?:password|passwd|secret|token|api[_-]?key)\s*[:=]\s*\S+)"
)


def _strings(value: Any, path: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(value, dict):
        for key, child in value.items():
            here = f"{path}.{key}" if path else str(key)
            yield here, str(key)
            yield from _strings(child, here)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _strings(child, f"{path}.{index}")
    elif isinstance(value, str):
        yield path, value


def credential_issues(data: dict[str, Any]) -> list[Issue]:
    message = "looks like a credential; remove it and rotate it if it is real"
    return [
        Issue("CREDENTIAL", p, message) for p, text in _strings(data) if _CREDENTIAL.search(text)
    ]


def _network_issues(config: CustomerFoundation) -> list[Issue]:
    network = config.spec.network
    declared = [
        *(("spec.network.environments.prod.cidrs", c) for c in network.environments.prod.cidrs),
        *(
            ("spec.network.environments.nonprod.cidrs", c)
            for c in network.environments.nonprod.cidrs
        ),
        *(("spec.network.connected_external_cidrs", c) for c in network.connected_external_cidrs),
    ]
    issues: list[Issue] = []
    parsed: list[tuple[str, IPv4Network]] = []
    for path, text in declared:
        try:
            cidr = IPv4Network(text)
        except ValueError:
            issues.append(Issue("CIDR_INVALID", path, f"{text} is not a valid network address"))
            continue
        parsed.append((path, cidr))
        external = path.endswith("connected_external_cidrs")
        if not external and not any(cidr.subnet_of(private) for private in PRIVATE_RANGES):
            issues.append(Issue("CIDR_PUBLIC", path, f"{cidr} is not a private range"))
    for (path_a, a), (path_b, b) in combinations(parsed, 2):
        if a.overlaps(b):
            issues.append(Issue("CIDR_OVERLAP", path_b, f"{b} overlaps {a} declared at {path_a}"))
    return issues


def _subnet_issues(config: CustomerFoundation) -> list[Issue]:
    """Subnet ranges are permanent, so mistakes must be found before anything is built."""
    issues: list[Issue] = []
    for name, environment in config.spec.network.environments:
        base = f"spec.network.environments.{name}"
        available = [IPv4Network(cidr) for cidr in environment.cidrs]
        used: list[tuple[str, IPv4Network]] = []
        for key, subnet in environment.subnets.items():
            path = f"{base}.subnets.{key}"
            if subnet.region and subnet.region not in config.spec.regions.allowed:
                message = "must be listed in regions.allowed"
                issues.append(Issue("REGION", f"{path}.region", message))
            ranges = {f"{path}.range": subnet.range}
            ranges |= {
                f"{path}.secondary_ranges.{k}": v for k, v in subnet.secondary_ranges.items()
            }
            for place, text in ranges.items():
                try:
                    cidr = IPv4Network(text)
                except ValueError:
                    message = f"{text} is not a valid network address"
                    issues.append(Issue("CIDR_INVALID", place, message))
                    continue
                if cidr.prefixlen > 29:
                    issues.append(Issue("SUBNET", place, f"{cidr} is too small; GCP needs /29"))
                if cidr.overlaps(DOCKER_RANGE):
                    message = f"{cidr} overlaps {DOCKER_RANGE}, which containers use internally"
                    issues.append(Issue("SUBNET", place, message))
                if not any(cidr.subnet_of(outer) for outer in available):
                    message = f"{cidr} is outside the ranges of this environment"
                    issues.append(Issue("SUBNET", place, message))
                issues += [
                    Issue("CIDR_OVERLAP", place, f"{cidr} overlaps {other} declared at {where}")
                    for where, other in used
                    if cidr.overlaps(other)
                ]
                used.append((place, cidr))
        issues += _firewall_issues(base, environment)
    return issues


# A port range that opens everything.
WHOLE_RANGE = {"0-65535", "1-65535"}


def _firewall_issues(base: str, environment: Environment) -> list[Issue]:
    issues: list[Issue] = []
    priorities: dict[int, str] = {}
    for key, rule in environment.firewall_rules.items():
        path = f"{base}.firewall_rules.{key}"
        if other := priorities.get(rule.priority):
            message = f"{rule.priority} is already used by {other}"
            issues.append(Issue("FIREWALL", f"{path}.priority", message))
        priorities[rule.priority] = key
        if (rule.protocol == "icmp") == bool(rule.ports):
            message = "are required for tcp and udp, and not allowed for icmp"
            issues.append(Issue("FIREWALL", f"{path}.ports", message))
        for side, cidrs in (("from", rule.from_), ("to", rule.to)):
            for text in cidrs:
                try:
                    cidr = IPv4Network(text)
                except ValueError:
                    message = f"{text} is not a valid network address"
                    issues.append(Issue("CIDR_INVALID", f"{path}.{side}", message))
                    continue
                # Only an outbound rule may name the internet, and only as its destination.
                if cidr.prefixlen < 8 and (rule.direction, side) != ("egress", "to"):
                    message = f"{cidr} is too broad; use /8 or smaller"
                    issues.append(Issue("FIREWALL", f"{path}.{side}", message))
                # And then only for named ports, so no rule opens every way out.
                elif cidr.prefixlen < 8 and (
                    rule.protocol == "icmp" or WHOLE_RANGE & {*rule.ports}
                ):
                    message = f"{cidr} is reachable only on named TCP or UDP ports"
                    issues.append(Issue("FIREWALL", f"{path}.{side}", message))
    return issues


def _adoption_issues(config: CustomerFoundation) -> list[Issue]:
    """One existing folder or project can be adopted once, and never as a foundation project."""
    hierarchy, issues = config.spec.hierarchy, []
    folders = [(f"existing_folder_ids.{k}", v) for k, v in hierarchy.existing_folder_ids.items()]
    folders += [
        (f"additional_folders.{key}.existing_folder_id", folder.existing_folder_id)
        for key, folder in hierarchy.additional_folders.items()
        if folder.existing_folder_id
    ]
    seen: dict[str, str] = {}
    for path, folder_id in folders:
        if other := seen.get(folder_id):
            message = f"folder {folder_id} is already adopted by {other}"
            issues.append(Issue("ADOPTION", f"spec.hierarchy.{path}", message))
        seen[folder_id] = path
    projects: dict[str, str] = {}
    prefix = f"{config.metadata.customer_id}-"
    for key, project in config.spec.projects.additional.items():
        if not (existing := project.existing_project_id):
            continue
        path = f"spec.projects.additional.{key}.existing_project_id"
        if other := projects.get(existing):
            issues.append(Issue("ADOPTION", path, f"{existing} is already adopted by {other}"))
        projects[existing] = key
        reserved = {
            f"{prefix}{name}-{config.spec.projects.id_suffix}" for name in RESERVED_PROJECTS
        }
        if existing in reserved:
            issues.append(Issue("ADOPTION", path, f"{existing} is a foundation project"))
    return issues


def _folder_issues(config: CustomerFoundation) -> list[Issue]:
    hierarchy = config.spec.hierarchy
    names = hierarchy.display_names.model_dump()
    issues: list[Issue] = []
    # Bootstrap creates its folder first, so that name is already taken.
    taken: set[tuple[str | None, str]] = {(None, "bootstrap")}
    folders: list[tuple[str, str | None, str]] = [
        (f"display_names.{key}", None, name) for key, name in names.items()
    ]
    for key, folder in hierarchy.additional_folders.items():
        path = f"additional_folders.{key}"
        if key in names:
            message = "is a mandatory folder; rename it in display_names"
            issues.append(Issue("FOLDER", f"spec.hierarchy.{path}", message))
        folders.append((path, folder.parent, folder.display_name))
    for path, parent, name in folders:
        if (parent, name.casefold()) in taken:
            message = f"{name} is already used by a folder with the same parent"
            issues.append(Issue("FOLDER", f"spec.hierarchy.{path}", message))
        taken.add((parent, name.casefold()))
    return issues


def _project_issues(config: CustomerFoundation) -> list[Issue]:
    hierarchy, projects = config.spec.hierarchy, config.spec.projects
    folders = {*hierarchy.display_names.model_dump(), *hierarchy.additional_folders}
    issues: list[Issue] = []
    for key, project in projects.additional.items():
        path = f"spec.projects.additional.{key}"
        if key in RESERVED_PROJECTS:
            issues.append(Issue("PROJECT", path, "is reserved for a foundation project"))
        if project.folder not in folders:
            message = f"{project.folder} is not a folder key in spec.hierarchy"
            issues.append(Issue("PROJECT", f"{path}.folder", message))
        generated = f"{config.metadata.customer_id}-{key}-{projects.id_suffix}"
        project_id = project.existing_project_id or generated
        if project.existing_project_id and project.subnets:
            # The network policies find service projects by their generated ID.
            message = "an adopted project cannot join a shared network yet; attach it by hand"
            issues.append(Issue("PROJECT", f"{path}.existing_project_id", message))
        if len(project_id) > MAX_PROJECT_ID:
            message = f"the project ID {project_id} is longer than {MAX_PROJECT_ID} characters"
            issues.append(Issue("PROJECT", path, message))
        if any(word in project_id for word in ("google", "ssl")):
            message = f"the project ID {project_id} contains a word that GCP rejects"
            issues.append(Issue("PROJECT", path, message))
        issues += _sharing_issues(config, key, project)
    return issues


def _sharing_issues(
    config: CustomerFoundation, key: str, project: AdditionalProject
) -> list[Issue]:
    """A project may join only the network of its own environment, from the matching folder."""
    if not project.subnets:
        return []
    path = f"spec.projects.additional.{key}"
    folder: str | None = project.folder
    additional = config.spec.hierarchy.additional_folders
    while folder in additional:
        folder = additional[folder].parent
    expected = {"prod": "production", "nonprod": "nonproduction"}.get(project.environment)
    if expected is None or folder != expected:
        message = "need environment prod in the production folder, or nonprod in nonproduction"
        return [Issue("PROJECT", f"{path}.subnets", message)]
    issues: list[Issue] = []
    environment = dict(config.spec.network.environments)[project.environment]
    for name in project.subnets:
        if name not in environment.subnets:
            message = f"{name} is not a subnet of {project.environment}"
            issues.append(Issue("PROJECT", f"{path}.subnets", message))
    if "compute.googleapis.com" not in project.apis:
        message = "must include compute.googleapis.com to use a shared network"
        issues.append(Issue("PROJECT", f"{path}.apis", message))
    return issues


def _region_issues(config: CustomerFoundation) -> list[Issue]:
    spec = config.spec
    allowed = spec.regions.allowed
    issues: list[Issue] = []
    if spec.regions.primary not in allowed:
        issues.append(Issue("REGION", "spec.regions.primary", "must be listed in regions.allowed"))
    if spec.gke.enabled and spec.gke.location != spec.regions.primary:
        # The key that encrypts Kubernetes secrets is there, and it must be in the same region.
        issues.append(Issue("REGION", "spec.gke.location", "must be the same as regions.primary"))
    path, export = "spec.finops.export_location", spec.finops.export_location
    if export and export not in allowed:
        issues.append(Issue("REGION", path, "must be listed in regions.allowed"))
    if (export or spec.regions.primary) not in BILLING_EXPORT_REGIONS:
        message = "must name an allowed region that Google supports for billing export"
        issues.append(Issue("REGION", path, message))
    return issues


def _gke_issues(config: CustomerFoundation) -> list[Issue]:
    """A cluster's subnet cannot change later, so it must exist and be large enough now."""
    spec = config.spec
    if not spec.gke.enabled:
        return []
    issues: list[Issue] = []
    pools = spec.gke.node_pools
    for name, pool in pools.items():
        if pool.max_nodes < pool.min_nodes:
            message = "max_nodes is lower than min_nodes"
            issues.append(Issue("GKE", f"spec.gke.node_pools.{name}", message))
    if not any(pool.min_nodes for pool in pools.values()):
        message = "at least one pool must keep a node, or Kubernetes itself cannot run"
        issues.append(Issue("GKE", "spec.gke.node_pools", message))

    # Every upgrade adds one node per pool and zone for a while.
    nodes = sum(pool.max_nodes + ZONES for pool in pools.values())
    for name in spec.gke.environments:
        path = f"spec.network.environments.{name}.subnets.gke"
        subnet = dict(spec.network.environments)[name].subnets.get("gke")
        if subnet is None or set(subnet.secondary_ranges) != {"pods", "services"}:
            message = "is needed by the cluster, with the secondary ranges pods and services"
            issues.append(Issue("GKE", path, message))
            continue
        if subnet.region not in (None, spec.gke.location):
            issues.append(Issue("GKE", f"{path}.region", "must be the same as spec.gke.location"))
        room = IPv4Network(subnet.range, strict=False).num_addresses - RESERVED_ADDRESSES
        if nodes > room:
            message = f"has room for {room} nodes, but the node pools can grow to {nodes}"
            issues.append(Issue("GKE", f"{path}.range", message))
        pods = IPv4Network(subnet.secondary_ranges["pods"], strict=False)
        room = pods.num_addresses // ADDRESSES_PER_NODE
        if nodes > room:
            message = f"has room for {room} nodes, but the node pools can grow to {nodes}"
            issues.append(Issue("GKE", f"{path}.secondary_ranges.pods", message))
    return issues


def _backup_issues(config: CustomerFoundation) -> list[Issue]:
    """The place of a backup plan is permanent, so a mistake must not reach GCP."""
    spec, backup = config.spec, config.spec.backup
    issues: list[Issue] = []
    others = [region for region in spec.regions.allowed if region != spec.regions.primary]
    if backup.cross_region and backup.location not in others:
        message = "must name another region from regions.allowed, because cross_region is true"
        issues.append(Issue("REGION", "spec.backup.location", message))
    if not backup.cross_region and backup.location not in (None, spec.regions.primary):
        message = "needs cross_region to be true"
        issues.append(Issue("REGION", "spec.backup.location", message))
    if backup.profile != "STANDARD" and not backup.cross_region:
        message = f"the {backup.profile} profile requires cross-region backup"
        issues.append(Issue("BACKUP", "spec.backup.cross_region", message))
    longest = MAX_BACKUPS * BACKUP_TARGETS[backup.profile] // 1440
    if backup.retention_days > longest:
        message = f"Google keeps {backup.profile} backups for {longest} days at most"
        issues.append(Issue("BACKUP", "spec.backup.retention_days", message))
    if backup.delete_lock_days > backup.retention_days:
        message = "is longer than retention_days"
        issues.append(Issue("BACKUP", "spec.backup.delete_lock_days", message))
    return issues


def _security_issues(config: CustomerFoundation) -> list[Issue]:
    spec = config.spec.security
    issues: list[Issue] = []
    if spec.vpc_service_controls:
        # Accepting it would suggest a protection that does not exist.
        message = "is not available yet; set it to false"
        issues.append(Issue("UNAVAILABLE", "spec.security.vpc_service_controls", message))
    users = [("secrets", name, "readers", item.readers) for name, item in spec.secrets.items()]
    for name, repository in spec.image_repositories.items():
        users.append(("image_repositories", name, "readers", repository.readers))
        users.append(("image_repositories", name, "writers", repository.writers))
    for section, name, kind, accounts in users:
        for user in accounts:
            if user.project not in config.spec.projects.additional:
                path = f"spec.security.{section}.{name}.{kind}"
                message = f"{user.project} is not listed in spec.projects.additional"
                issues.append(Issue("ACCESS", path, message))
    return issues


def _policy_issues(config: CustomerFoundation) -> list[Issue]:
    spec = config.spec
    issues: list[Issue] = []
    thresholds = spec.finops.alert_thresholds
    if thresholds != sorted(set(thresholds)):
        message = "must be unique and in ascending order"
        issues.append(Issue("BUDGET", "spec.finops.alert_thresholds", message))
    wanted, current = config.metadata.framework_version.split("."), __version__.split(".")
    # Before 1.0 a minor release may break compatibility, so it must match as well.
    significant = 2 if current[0] == "0" else 1
    if wanted[:significant] != current[:significant]:
        message = f"is not compatible with framework {__version__}"
        issues.append(Issue("VERSION", "metadata.framework_version", message))
    return issues


def _parse_failure(error: ValidationError) -> list[Issue]:
    return [
        Issue("MODEL", ".".join(map(str, item["loc"])), item["msg"])
        for item in error.errors(include_input=False, include_url=False)
    ]


def validate_customer(data: dict[str, Any]) -> tuple[CustomerFoundation | None, list[Issue]]:
    """Return the typed configuration, or None together with every problem found."""
    issues = credential_issues(data) + schema_issues("customer", data)
    if issues:
        return None, issues
    try:
        config = CustomerFoundation.model_validate(data)
    except ValidationError as error:
        return None, _parse_failure(error)
    issues = [
        *_folder_issues(config),
        *_adoption_issues(config),
        *_project_issues(config),
        *(_network_issues(config) or _subnet_issues(config)),
        *_region_issues(config),
        *_gke_issues(config),
        *_backup_issues(config),
        *_security_issues(config),
        *_policy_issues(config),
    ]
    return (None, issues) if issues else (config, [])


DESTRUCTIVE = "foundation.destructiveChange"


def load_controls(path: Path = FRAMEWORK_ROOT / "baselines" / "controls.yaml") -> dict[str, bool]:
    """Map each mandatory control to whether an exception to it is possible."""
    controls = load_yaml(path)["controls"]
    return {name: bool(control["exceptable"]) for name, control in controls.items()}


def _list_controls(path: Path = FRAMEWORK_ROOT / "baselines" / "controls.yaml") -> set[str]:
    """Controls enforced by a list constraint, whose exceptions must name what they add."""
    controls = load_yaml(path)["controls"]
    return {name for name, c in controls.items() if "constraint" in c and c["rule"] != "enforce"}


def _value_issues(path: str, control: str, values: list[str], addresses: list[str]) -> list[Issue]:
    issues = []
    lists = _list_controls()
    if control in lists and not values:
        message = "an exception to a list constraint must name the values it adds"
        issues.append(Issue("EXCEPTION_VALUES", f"{path}.allowed_values", message))
    if control not in lists and values:
        message = "only an exception to a list constraint can name values"
        issues.append(Issue("EXCEPTION_VALUES", f"{path}.allowed_values", message))
    if (control == DESTRUCTIVE) != bool(addresses):
        message = f"addresses are required for {DESTRUCTIVE}, and allowed for nothing else"
        issues.append(Issue("EXCEPTION_VALUES", f"{path}.addresses", message))
    return issues


def validate_exceptions(data: dict[str, Any], today: date) -> list[Issue]:
    issues = credential_issues(data) + schema_issues("exceptions", data)
    if issues:
        return issues
    try:
        parsed = SecurityExceptions.model_validate(data)
    except ValidationError as error:
        return _parse_failure(error)

    controls = load_controls()
    seen: set[str] = set()
    lifted: set[tuple[str, str]] = set()
    for index, item in enumerate(parsed.exceptions):
        path = f"exceptions.{index}"
        if item.id in seen:
            issues.append(Issue("EXCEPTION_DUPLICATE", f"{path}.id", f"{item.id} is already used"))
        seen.add(item.id)
        if (item.control, item.scope) in lifted:
            message = "another exception already covers this control and scope"
            issues.append(Issue("EXCEPTION_DUPLICATE", path, message))
        lifted.add((item.control, item.scope))
        if item.control not in controls:
            issues.append(Issue("EXCEPTION_CONTROL", f"{path}.control", "is not a known control"))
        elif not controls[item.control]:
            message = f"{item.control} can never be excepted"
            issues.append(Issue("EXCEPTION_FORBIDDEN", f"{path}.control", message))
        issues += _value_issues(path, item.control, item.allowed_values, item.addresses)
        if item.approved_by.casefold() == item.owner.casefold():
            message = "the owner cannot approve their own exception"
            issues.append(Issue("EXCEPTION_APPROVAL", f"{path}.approved_by", message))
        if item.approved_on > today:
            message = "is in the future"
            issues.append(Issue("EXCEPTION_DATE", f"{path}.approved_on", message))
        if item.expires_on <= today:
            issues.append(
                Issue("EXCEPTION_EXPIRED", f"{path}.expires_on", f"{item.id} has expired")
            )
        if not timedelta(0) < item.expires_on - item.approved_on <= timedelta(MAX_EXCEPTION_DAYS):
            message = f"must be 1 to {MAX_EXCEPTION_DAYS} days after approval"
            issues.append(Issue("EXCEPTION_DATE", f"{path}.expires_on", message))
    return issues
