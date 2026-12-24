"""Typed view of configuration that has already passed its JSON Schema."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Metadata(_Model):
    customer_id: str
    customer_name: str
    framework_version: str


class Organization(_Model):
    organization_id: str
    directory_customer_id: str
    existing_policies: list[str] = Field(default_factory=list)
    billing_account_id: str


class Regions(_Model):
    primary: str
    allowed: list[str]


class FolderNames(_Model):
    """The mandatory folders. These defaults are the only place their names are set."""

    security: str = "Security"
    networking: str = "Networking"
    production: str = "Production"
    nonproduction: str = "Non-production"
    sandbox: str = "Sandbox"


class AdditionalFolder(_Model):
    display_name: str
    parent: str | None = None
    existing_folder_id: str | None = None


class Hierarchy(_Model):
    display_names: FolderNames = Field(default_factory=FolderNames)
    existing_folder_ids: dict[str, str] = Field(default_factory=dict)
    additional_folders: dict[str, AdditionalFolder] = Field(default_factory=dict)


class AdditionalProject(_Model):
    display_name: str
    folder: str
    environment: str
    application: str
    cost_center: str | None = None
    owner: str | None = None
    existing_project_id: str | None = None
    apis: list[str] = Field(default_factory=list)
    subnets: list[str] = Field(default_factory=list)


class Projects(_Model):
    id_suffix: str
    cost_center: str
    owner: str
    additional: dict[str, AdditionalProject] = Field(default_factory=dict)


class Groups(_Model):
    auditors: str | None = None
    cluster_admins: str | None = None
    cost_viewers: str | None = None
    network_admins: str | None = None
    observability_admins: str | None = None
    platform_engineers: str | None = None
    recovery_admins: str | None = None
    security_admins: str | None = None


class Access(_Model):
    groups: Groups = Field(default_factory=Groups)
    break_glass_accounts: list[str] = Field(default_factory=list)
    organization_admins: list[str] = Field(default_factory=list)


class AuditLogs(_Model):
    # Google keeps its own copy of administrative activity for 400 days.
    retention_days: int = 400
    # Production keeps audit logs out of reach of everyone. Test organizations set false.
    lock_retention: bool = True


class Subnet(_Model):
    range: str
    region: str | None = None
    secondary_ranges: dict[str, str] = Field(default_factory=dict)


class FirewallRule(_Model):
    description: str
    direction: Literal["ingress", "egress"]
    priority: int
    from_: list[str] = Field(alias="from", serialization_alias="from")
    to: list[str]
    protocol: Literal["tcp", "udp", "icmp"]
    ports: list[str] = Field(default_factory=list)
    # Empty means every machine on the network.
    target_service_accounts: list[str] = Field(default_factory=list)


class Environment(_Model):
    cidrs: list[str]
    subnets: dict[str, Subnet]
    firewall_rules: dict[str, FirewallRule] = Field(default_factory=dict)


class Environments(_Model):
    prod: Environment
    nonprod: Environment


class Network(_Model):
    profile: Literal["shared_vpc"]
    environments: Environments
    connected_external_cidrs: list[str] = Field(default_factory=list)
    flow_log_sampling: float = 0.5
    nat_enabled: bool = True
    # If set, HTTPS to the internet reaches only these domains instead of every address.
    egress_domains: list[str] = Field(default_factory=list)


class ServiceAccount(_Model):
    project: str
    account: str


class Secret(_Model):
    readers: list[ServiceAccount] = Field(default_factory=list)


class ImageRepository(_Model):
    readers: list[ServiceAccount] = Field(default_factory=list)
    writers: list[ServiceAccount] = Field(default_factory=list)


class Security(_Model):
    vpc_service_controls: bool = False
    scc_tier: Literal["none", "standard", "premium"] = "standard"
    vulnerability_scanning: bool = True
    secrets: dict[str, Secret] = Field(default_factory=dict)
    image_repositories: dict[str, ImageRepository] = Field(default_factory=dict)


class Monitoring(_Model):
    alert_emails: list[str]


class NodePool(_Model):
    machine_type: str
    min_nodes: int
    max_nodes: int
    disk_size_gb: int = 100


class MaintenanceWindow(_Model):
    days: list[str] = Field(default_factory=lambda: ["SA", "SU"])
    start_time: str = "18:00"
    hours: int = 8


class Gke(_Model):
    enabled: bool = False
    location: str | None = None
    release_channel: Literal["RAPID", "REGULAR", "STABLE", "EXTENDED"] | None = None
    environments: list[Literal["prod", "nonprod"]] = Field(default_factory=list)
    admin_access: Literal["private", "dns"] = "private"
    node_pools: dict[str, NodePool] = Field(default_factory=dict)
    maintenance_window: MaintenanceWindow = Field(default_factory=MaintenanceWindow)
    allowed_images: list[str] = Field(default_factory=list)


class Finops(_Model):
    budget_amount: int
    currency: str
    alert_thresholds: list[float] = Field(default_factory=lambda: [0.5, 0.8, 1.0])
    alert_emails: list[str] = Field(default_factory=list)
    export_location: str | None = None


class Backup(_Model):
    profile: Literal["STANDARD", "BUSINESS", "CRITICAL"]
    cross_region: bool = False
    location: str | None = None
    retention_days: int
    delete_lock_days: int = 7


class Approvals(_Model):
    customer_approver_required: bool = False


class Spec(_Model):
    organization: Organization
    regions: Regions
    hierarchy: Hierarchy = Field(default_factory=Hierarchy)
    projects: Projects
    access: Access = Field(default_factory=Access)
    audit_logs: AuditLogs = Field(default_factory=AuditLogs)
    network: Network
    security: Security = Field(default_factory=Security)
    monitoring: Monitoring
    gke: Gke = Field(default_factory=Gke)
    finops: Finops
    backup: Backup
    approvals: Approvals = Field(default_factory=Approvals)


class CustomerFoundation(_Model):
    apiVersion: Literal["gcp-enterprise-foundation/v1"]
    kind: Literal["CustomerFoundation"]
    metadata: Metadata
    spec: Spec


class SecurityException(_Model):
    id: str
    control: str
    scope: str
    justification: str
    owner: str
    approved_by: str
    approval_reference: str
    approved_on: date
    expires_on: date
    allowed_values: list[str] = Field(default_factory=list)
    addresses: list[str] = Field(default_factory=list)


class SecurityExceptions(_Model):
    exceptions: list[SecurityException]
