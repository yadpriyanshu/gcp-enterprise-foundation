"""Check that resource types and attributes named by the policies exist in the pinned provider.

A misspelled attribute would otherwise make a rule silently wrong.
"""

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROVIDER = "registry.terraform.io/hashicorp/google"
# Attributes the policies read. Update this list together with the policies.
PATHS = {
    "google_artifact_registry_repository": ["docker_config.immutable_tags"],
    "google_artifact_registry_repository_iam_member": ["member", "project", "repository", "role"],
    "google_bigquery_dataset": [
        "access",
        "default_encryption_configuration.kms_key_name",
        "default_partition_expiration_ms",
        "default_table_expiration_ms",
        "delete_contents_on_destroy",
        "labels",
        "location",
        "project",
    ],
    "google_billing_budget": [
        "all_updates_rule.disable_default_iam_recipients",
        "amount.specified_amount.currency_code",
        "amount.specified_amount.units",
        "billing_account",
        "budget_filter.calendar_period",
        "budget_filter.custom_period",
        "budget_filter.labels",
        "budget_filter.projects",
        "budget_filter.resource_ancestors",
        "budget_filter.services",
        "budget_filter.subaccounts",
        "threshold_rules.spend_basis",
        "threshold_rules.threshold_percent",
    ],
    "google_binary_authorization_policy": [
        "admission_whitelist_patterns.name_pattern",
        "cluster_admission_rules",
        "default_admission_rule.enforcement_mode",
        "default_admission_rule.evaluation_mode",
    ],
    "google_compute_firewall": [
        "allow",
        "direction",
        "source_ranges",
        "source_tags",
        "source_service_accounts",
    ],
    "google_compute_firewall_policy_rule": ["action", "direction", "match.src_ip_ranges"],
    "google_compute_network": ["auto_create_subnetworks"],
    "google_compute_network_firewall_policy_rule": ["action", "direction", "match.src_ip_ranges"],
    "google_compute_region_network_firewall_policy_rule": [
        "action",
        "direction",
        "match.src_ip_ranges",
    ],
    "google_container_cluster": [
        "addons_config.gke_backup_agent_config.enabled",
        "anonymous_authentication_config.mode",
        "binary_authorization.evaluation_mode",
        "control_plane_endpoints_config.dns_endpoint_config.allow_external_traffic",
        "control_plane_endpoints_config.dns_endpoint_config.enable_k8s_certs_via_dns",
        "control_plane_endpoints_config.dns_endpoint_config.enable_k8s_tokens_via_dns",
        "control_plane_endpoints_config.ip_endpoints_config.enabled",
        "database_encryption.key_name",
        "database_encryption.state",
        "datapath_provider",
        "deletion_protection",
        "enable_autopilot",
        "enable_legacy_abac",
        "enable_shielded_nodes",
        "location",
        "logging_config.enable_components",
        "master_auth.client_certificate_config.issue_client_certificate",
        "master_authorized_networks_config.cidr_blocks.cidr_block",
        "master_authorized_networks_config.gcp_public_cidrs_access_enabled",
        "private_cluster_config.enable_private_endpoint",
        "private_cluster_config.enable_private_nodes",
        "project",
        "release_channel.channel",
        "resource_labels",
        "workload_identity_config.workload_pool",
    ],
    "google_container_node_pool": [
        "autoscaling.total_max_node_count",
        "autoscaling.total_min_node_count",
        "management.auto_repair",
        "management.auto_upgrade",
        "name",
        "network_config.enable_private_nodes",
        "node_config.machine_type",
        "node_config.metadata",
        "node_config.service_account",
        "node_config.shielded_instance_config.enable_integrity_monitoring",
        "node_config.shielded_instance_config.enable_secure_boot",
        "node_config.workload_metadata_config.mode",
        "project",
    ],
    "google_folder": ["deletion_protection"],
    "google_folder_iam_member": ["member", "role"],
    "google_gke_backup_backup_channel": [
        "destination_project",
        "destination_project_id",
        "project",
    ],
    "google_gke_backup_backup_plan": [
        "backup_config.all_namespaces",
        "backup_config.encryption_key.gcp_kms_encryption_key",
        "backup_config.include_secrets",
        "backup_config.include_volume_data",
        "backup_config.permissive_mode",
        "backup_schedule.paused",
        "backup_schedule.rpo_config.target_rpo_minutes",
        "cluster",
        "deactivated",
        "location",
        "name",
        "project",
        "retention_policy.backup_delete_lock_days",
        "retention_policy.backup_retain_days",
    ],
    "google_gke_backup_restore_channel": [
        "destination_project",
        "destination_project_id",
        "name",
        "project",
    ],
    "google_iam_workload_identity_pool_provider": ["attribute_condition"],
    "google_compute_shared_vpc_host_project": ["project"],
    "google_compute_shared_vpc_service_project": ["host_project", "service_project"],
    "google_compute_subnetwork": ["log_config", "private_ip_google_access"],
    "google_compute_subnetwork_iam_member": ["member", "project", "role", "subnetwork"],
    "google_dns_managed_zone": ["visibility"],
    "google_kms_crypto_key": ["destroy_scheduled_duration", "labels", "rotation_period"],
    "google_kms_crypto_key_iam_member": ["crypto_key_id", "member", "role"],
    "google_logging_metric": ["bucket_name", "disabled", "filter", "name"],
    "google_logging_organization_sink": [
        "destination",
        "disabled",
        "exclusions",
        "filter",
        "include_children",
        "intercept_children",
    ],
    "google_logging_project_bucket_config": ["location", "retention_days"],
    "google_monitoring_alert_policy": [
        "conditions.condition_absent.duration",
        "conditions.condition_absent.filter",
        "conditions.condition_threshold.comparison",
        "conditions.condition_threshold.duration",
        "conditions.condition_threshold.filter",
        "conditions.condition_threshold.threshold_value",
        "enabled",
        "notification_channels",
        "project",
    ],
    "google_monitoring_dashboard": ["project"],
    "google_monitoring_monitored_project": ["metrics_scope"],
    "google_monitoring_notification_channel": ["enabled", "labels", "project", "type"],
    "google_org_policy_policy": [
        "name",
        "parent",
        "spec.inherit_from_parent",
        "spec.reset",
        "spec.rules.allow_all",
        "spec.rules.condition",
        "spec.rules.deny_all",
        "spec.rules.enforce",
        "spec.rules.parameters",
        "spec.rules.values.allowed_values",
        "spec.rules.values.denied_values",
    ],
    "google_organization_iam_custom_role": ["permissions"],
    "google_project": ["billing_account", "auto_create_network", "deletion_policy", "labels"],
    "google_project_iam_custom_role": ["permissions"],
    "google_project_iam_member": ["member", "project", "role"],
    "google_pubsub_topic": ["message_storage_policy.allowed_persistence_regions"],
    "google_scc_v2_organization_notification_config": [
        "location",
        "organization",
        "pubsub_topic",
        "streaming_config.filter",
    ],
    "google_secret_manager_secret": [
        "deletion_protection",
        "replication.user_managed.replicas.location",
    ],
    "google_secret_manager_secret_iam_member": ["member", "project", "role", "secret_id"],
    "google_sql_database_instance": ["deletion_protection"],
    "google_storage_bucket": [
        "encryption.default_kms_key_name",
        "force_destroy",
        "labels",
        "location",
        "project",
        "public_access_prevention",
        "uniform_bucket_level_access",
    ],
}


def exists(block: dict[str, Any], path: str) -> bool:
    head, _, rest = path.partition(".")
    if head in block.get("block_types", {}):
        return not rest or exists(block["block_types"][head]["block"], rest)
    return not rest and head in block.get("attributes", {})


def main() -> int:
    terraform = str(ROOT / ".tools" / "bin" / "terraform")
    command = [terraform, "-chdir=bootstrap", "providers", "schema", "-json"]
    output = subprocess.run(command, cwd=ROOT, capture_output=True, check=True).stdout  # noqa: S603
    schemas = json.loads(output)["provider_schemas"][PROVIDER]["resource_schemas"]

    named: set[str] = set()
    for path in (ROOT / "policies").rglob("*.rego"):
        if not path.name.endswith("_test.rego"):
            named |= set(re.findall(r'"(google_[a-z_]+)"', path.read_text()))
    for types in yaml.safe_load((ROOT / "policies/data/resource_types.yaml").read_text()).values():
        named |= set(types)

    problems = [
        f"unknown resource type: {name}" for name in sorted((named | PATHS.keys()) - schemas.keys())
    ]
    for name, paths in PATHS.items():
        if name in schemas:
            block = schemas[name]["block"]
            problems += [
                f"unknown attribute: {name}.{path}" for path in paths if not exists(block, path)
            ]
    count = sum(map(len, PATHS.values()))
    print("\n".join(problems) or f"{len(named)} types and {count} attributes exist in the provider")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
