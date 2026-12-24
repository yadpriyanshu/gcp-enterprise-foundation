package foundation.gke

import data.lib.plan

clusters := plan.of_type({"google_container_cluster"})

node_pools := plan.of_type({"google_container_node_pool"})

deny contains plan.result("GKE-PRIVATE-NODES", rc, sprintf("enable_private_nodes %s, must be true", [plan.describe(rc, path)])) if {
	path := ["private_cluster_config", 0, "enable_private_nodes"]
	some rc in clusters
	not plan.known_equals(rc, path, true)
}

deny contains plan.result("GKE-PUBLIC-ENDPOINT", rc, "the control plane is reachable at a public address, or this is unknown") if {
	some rc in clusters
	not endpoint_private(rc)
}

endpoint_private(rc) if plan.known_equals(rc, ["private_cluster_config", 0, "enable_private_endpoint"], true)

endpoint_private(rc) if {
	plan.known_equals(rc, ["control_plane_endpoints_config", 0, "ip_endpoints_config", 0, "enabled"], false)
}

deny contains plan.result("GKE-WORKLOAD-IDENTITY", rc, sprintf("workload_pool %s", [plan.describe(rc, path)])) if {
	path := ["workload_identity_config", 0, "workload_pool"]
	some rc in clusters

	# Autopilot always enables it.
	not plan.known_equals(rc, ["enable_autopilot"], true)
	not has_pool(rc, path)
}

has_pool(rc, path) if {
	not plan.unknown(rc, path)
	endswith(plan.value(rc, path), ".svc.id.goog")
}

deny contains plan.result("GKE-WORKLOAD-IDENTITY", rc, sprintf("node metadata mode %s, must be \"GKE_METADATA\"", [plan.describe(rc, path)])) if {
	path := ["node_config", 0, "workload_metadata_config", 0, "mode"]
	some rc in node_pools
	not plan.known_equals(rc, path, "GKE_METADATA")
}

# The rest compares each cluster with customer.yaml and with the fixed settings of the
# foundation. No exception is possible.
environments := {project_id(key): environment |
	some environment, key in {"prod": "gkep", "nonprod": "gken"}
	data.spec.gke.enabled
	environment in data.spec.gke.environments
}

project_id(key) := sprintf("%s-%s-%s", [data.metadata.customer_id, key, data.spec.projects.id_suffix])

deny contains plan.result("GKE-CLUSTER", rc, sprintf("project %s, which is not one of the customer's cluster projects", [plan.describe(rc, path)])) if {
	path := ["project"]
	some rc in clusters
	not in_cluster_project(rc)
}

in_cluster_project(rc) if {
	not plan.unknown(rc, ["project"])
	environments[plan.value(rc, ["project"])]
}

deny contains plan.result("GKE-CLUSTER", rc, sprintf("%s %s, must be %v", [concat(".", [part | some part in path; is_string(part)]), plan.describe(rc, path), want])) if {
	some rc in clusters
	some path, want in cluster_settings
	not plan.known_equals(rc, path, want)
}

admin_access := object.get(data.spec.gke, "admin_access", "private")

deny contains plan.result("GKE-CLUSTER", rc, "must not be an Autopilot cluster") if {
	some rc in clusters
	not standard(rc)
}

standard(rc) if {
	not plan.unknown(rc, ["enable_autopilot"])
	plan.value(rc, ["enable_autopilot"]) in {null, false}
}

# Only the cluster's own environment and connected networks may reach a private address.
deny contains plan.result("GKE-CLUSTER", rc, "the control plane may be reached from ranges that are not in customer.yaml") if {
	some rc in clusters
	admin_access == "private"
	not known_ranges_only(rc)
}

known_ranges_only(rc) if {
	path := ["master_authorized_networks_config", 0]
	not plan.unknown(rc, array.concat(path, ["cidr_blocks"]))
	plan.known_equals(rc, array.concat(path, ["gcp_public_cidrs_access_enabled"]), false)
	environment := environments[plan.value(rc, ["project"])]
	allowed := array.concat(data.spec.network.environments[environment].cidrs, object.get(data.spec.network, "connected_external_cidrs", []))
	used := {block.cidr_block | some block in plan.value(rc, array.concat(path, ["cidr_blocks"]))}
	count(used) > 0
	count(used - {range | some range in allowed}) == 0
}

endpoints(block, setting) := ["control_plane_endpoints_config", 0, block, 0, setting]

cluster_settings := {
	["location"]: data.spec.gke.location,
	["release_channel", 0, "channel"]: data.spec.gke.release_channel,
	["binary_authorization", 0, "evaluation_mode"]: "PROJECT_SINGLETON_POLICY_ENFORCE",
	["datapath_provider"]: "ADVANCED_DATAPATH",
	["addons_config", 0, "gke_backup_agent_config", 0, "enabled"]: true,
	["enable_shielded_nodes"]: true,
	["enable_legacy_abac"]: false,
	["security_posture_config", 0, "mode"]: "BASIC",
	["security_posture_config", 0, "vulnerability_mode"]: "VULNERABILITY_BASIC",
	["master_auth", 0, "client_certificate_config", 0, "issue_client_certificate"]: false,
	["anonymous_authentication_config", 0, "mode"]: "LIMITED",
	endpoints("dns_endpoint_config", "allow_external_traffic"): admin_access == "dns",
	endpoints("dns_endpoint_config", "enable_k8s_tokens_via_dns"): false,
	endpoints("dns_endpoint_config", "enable_k8s_certs_via_dns"): false,
	endpoints("ip_endpoints_config", "enabled"): admin_access == "private",
	["database_encryption", 0, "key_name"]: sprintf("projects/%s/locations/%s/keyRings/foundation/cryptoKeys/gke", [project_id("kms"), data.spec.regions.primary]),
}

# Google may report the wider setting, which encrypts every object and not only secrets.
deny contains plan.result("GKE-CLUSTER", rc, "Kubernetes secrets must be encrypted with the customer's key") if {
	some rc in clusters
	not encrypted(rc)
}

encrypted(rc) if {
	path := ["database_encryption", 0, "state"]
	not plan.unknown(rc, path)
	plan.value(rc, path) in {"ENCRYPTED", "ALL_OBJECTS_ENCRYPTION_ENABLED"}
}

deny contains plan.result("GKE-CLUSTER", rc, "must send the logs of its system and workloads to Cloud Logging") if {
	some rc in clusters
	not logged(rc)
}

logged(rc) if {
	path := ["logging_config", 0, "enable_components"]
	not plan.unknown(rc, path)
	count({"SYSTEM_COMPONENTS", "WORKLOADS"} - {part | some part in plan.value(rc, path)}) == 0
}

deny contains plan.result("GKE-NODES", rc, sprintf("%s %s, must be %v", [concat(".", [part | some part in path; is_string(part)]), plan.describe(rc, path), want])) if {
	some rc in node_pools
	some path, want in node_settings
	not plan.known_equals(rc, path, want)
}

node_settings := {
	["management", 0, "auto_repair"]: true,
	["management", 0, "auto_upgrade"]: true,
	["network_config", 0, "enable_private_nodes"]: true,
	["node_config", 0, "shielded_instance_config", 0, "enable_secure_boot"]: true,
	["node_config", 0, "shielded_instance_config", 0, "enable_integrity_monitoring"]: true,
	["node_config", 0, "metadata", "disable-legacy-endpoints"]: "true",
}

deny contains plan.result("GKE-NODES", rc, sprintf("service_account %s, must be the node account of its own cluster project", [plan.describe(rc, path)])) if {
	path := ["node_config", 0, "service_account"]
	some rc in node_pools
	not node_account(rc, path)
}

node_account(rc, path) if {
	project := plan.value(rc, ["project"])
	environments[project]
	not plan.unknown(rc, ["project"])
	plan.known_equals(rc, path, sprintf("gke-nodes@%s.iam.gserviceaccount.com", [project]))
}

# The cost of a cluster follows its nodes, so their limits must be the reviewed ones.
deny contains plan.result("GKE-NODES", rc, "name, machine type or node limits differ from customer.yaml") if {
	some rc in node_pools
	not configured_size(rc)
}

configured_size(rc) if {
	some name, pool in data.spec.gke.node_pools
	pool_named(rc, name)
	plan.known_equals(rc, ["node_config", 0, "machine_type"], pool.machine_type)
	plan.known_equals(rc, ["autoscaling", 0, "total_min_node_count"], pool.min_nodes)
	plan.known_equals(rc, ["autoscaling", 0, "total_max_node_count"], pool.max_nodes)
}

# A pool is created under a new name before the old one goes, so only the prefix is known.
pool_named(rc, name) if plan.known_equals(rc, ["name_prefix"], sprintf("%s-", [name]))

pool_named(rc, name) if {
	not rc.change.after.name_prefix
	plan.known_equals(rc, ["name"], name)
}
