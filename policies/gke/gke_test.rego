package foundation.gke_test

import data.foundation.gke
import data.lib.testing as t

settings := {"enabled": true, "environments": ["prod"], "location": "asia-south1", "release_channel": "REGULAR", "node_pools": {"general": {"machine_type": "e2-standard-4", "min_nodes": 3, "max_nodes": 9}}}

ids_with(rc, change) := result if {
	result := t.ids(gke.deny) with input as t.plan([rc])
		with data.metadata as {"customer_id": "customer-a"}
		with data.spec as {
			"projects": {"id_suffix": "x1"},
			"regions": {"primary": "asia-south1"},
			"network": {"connected_external_cidrs": ["192.168.0.0/16"], "environments": {"prod": {"cidrs": ["10.0.0.0/16"]}, "nonprod": {"cidrs": ["10.1.0.0/16"]}}},
			"gke": object.union(settings, change),
		}
}

ids(rc) := ids_with(rc, {})

endpoints(dns, ip) := {"control_plane_endpoints_config": [{
	"dns_endpoint_config": [{"allow_external_traffic": dns, "enable_k8s_tokens_via_dns": false, "enable_k8s_certs_via_dns": false}],
	"ip_endpoints_config": [{"enabled": ip}],
}]}

reachable_from(ranges) := {"master_authorized_networks_config": [{"gcp_public_cidrs_access_enabled": false, "cidr_blocks": [{"cidr_block": range} | some range in ranges]}]}

good := object.union_n([
	{
		"project": "customer-a-gkep-x1",
		"location": "asia-south1",
		"private_cluster_config": [{"enable_private_nodes": true, "enable_private_endpoint": true}],
		"workload_identity_config": [{"workload_pool": "customer-a-gkep-x1.svc.id.goog"}],
		"release_channel": [{"channel": "REGULAR"}],
		"binary_authorization": [{"evaluation_mode": "PROJECT_SINGLETON_POLICY_ENFORCE"}],
		"datapath_provider": "ADVANCED_DATAPATH",
		"addons_config": [{"gke_backup_agent_config": [{"enabled": true}]}],
		"enable_shielded_nodes": true,
		"enable_legacy_abac": false,
		"security_posture_config": [{"mode": "BASIC", "vulnerability_mode": "VULNERABILITY_BASIC"}],
		"master_auth": [{"client_certificate_config": [{"issue_client_certificate": false}]}],
		"anonymous_authentication_config": [{"mode": "LIMITED"}],
		"database_encryption": [{"state": "ENCRYPTED", "key_name": "projects/customer-a-kms-x1/locations/asia-south1/keyRings/foundation/cryptoKeys/gke"}],
		"logging_config": [{"enable_components": ["SYSTEM_COMPONENTS", "WORKLOADS"]}],
	},
	endpoints(false, true),
	reachable_from(["10.0.0.0/16", "192.168.0.0/16"]),
])

cluster(change) := t.rc("google_container_cluster", object.union(good, change))

test_compliant if {
	ids(cluster({})) == set()
	ids(cluster({"database_encryption": [object.union(good.database_encryption[0], {"state": "ALL_OBJECTS_ENCRYPTION_ENABLED"})]})) == set()
}

test_defaults_fail if {
	ids(t.rc("google_container_cluster", {})) == {"GKE-PRIVATE-NODES", "GKE-PUBLIC-ENDPOINT", "GKE-WORKLOAD-IDENTITY", "GKE-CLUSTER"}
}

test_public_endpoint if {
	open := {"private_cluster_config": [{"enable_private_nodes": true, "enable_private_endpoint": false}]}
	ids(cluster(open)) == {"GKE-PUBLIC-ENDPOINT"}
	ids_with(cluster(object.union(open, endpoints(true, false))), {"admin_access": "dns"}) == set()
}

test_admin_access_follows_the_setting if {
	ids(cluster(endpoints(true, true))) == {"GKE-CLUSTER"}
	ids_with(cluster({}), {"admin_access": "dns"}) == {"GKE-CLUSTER"}
	ids(cluster(reachable_from(["10.0.0.0/8"]))) == {"GKE-CLUSTER"}
	ids(cluster(reachable_from(["10.1.0.0/16"]))) == {"GKE-CLUSTER"}
	ids(cluster(reachable_from([]))) == {"GKE-CLUSTER"}
}

# GKE-02, offline half.
test_workload_identity if ids(cluster({"workload_identity_config": []})) == {"GKE-WORKLOAD-IDENTITY"}

test_fixed_settings if {
	every change in [
		{"project": "customer-a-shop-x1"},
		{"project": "customer-a-gken-x1"},
		{"location": "asia-south1-a"},
		{"release_channel": [{"channel": "RAPID"}]},
		{"binary_authorization": [{"evaluation_mode": "DISABLED"}]},
		{"datapath_provider": "LEGACY_DATAPATH"},
		{"enable_shielded_nodes": false},
		{"enable_autopilot": true},
		{"database_encryption": [{"state": "DECRYPTED", "key_name": good.database_encryption[0].key_name}]},
		{"database_encryption": [{"state": "ENCRYPTED", "key_name": "projects/other/locations/asia-south1/keyRings/foundation/cryptoKeys/gke"}]},
		{"logging_config": [{"enable_components": ["SYSTEM_COMPONENTS"]}]},
		{"security_posture_config": [{"mode": "DISABLED", "vulnerability_mode": "VULNERABILITY_BASIC"}]},
		{"security_posture_config": [{"mode": "BASIC", "vulnerability_mode": "VULNERABILITY_DISABLED"}]},
	] {
		ids(cluster(change)) == {"GKE-CLUSTER"}
	}
}

test_customer_without_clusters if {
	ids_with(cluster({}), {"enabled": false}) == {"GKE-CLUSTER"}
}

test_unknown if {
	rc := t.rc_unknown("google_container_cluster", good, {"private_cluster_config": true, "workload_identity_config": true})
	ids(rc) == {"GKE-PRIVATE-NODES", "GKE-PUBLIC-ENDPOINT", "GKE-WORKLOAD-IDENTITY"}
}

node := {
	"service_account": "gke-nodes@customer-a-gkep-x1.iam.gserviceaccount.com",
	"machine_type": "e2-standard-4",
	"metadata": {"disable-legacy-endpoints": "true"},
	"shielded_instance_config": [{"enable_secure_boot": true, "enable_integrity_monitoring": true}],
	"workload_metadata_config": [{"mode": "GKE_METADATA"}],
}

pool(change, node_change) := t.rc("google_container_node_pool", object.union(
	{
		"name": "general",
		"project": "customer-a-gkep-x1",
		"management": [{"auto_repair": true, "auto_upgrade": true}],
		"network_config": [{"enable_private_nodes": true}],
		"autoscaling": [{"total_min_node_count": 3, "total_max_node_count": 9}],
		"node_config": [object.union(node, node_change)],
	},
	change,
))

test_node_metadata if {
	ids(pool({}, {})) == set()
	ids(pool({}, {"workload_metadata_config": [{"mode": "GCE_METADATA"}]})) == {"GKE-WORKLOAD-IDENTITY"}
	ids(t.rc("google_container_node_pool", {})) == {"GKE-WORKLOAD-IDENTITY", "GKE-NODES"}
}

test_nodes if {
	every node_change in [
		{"service_account": "1-compute@developer.gserviceaccount.com"},
		{"service_account": "default"},
		{"machine_type": "m3-ultramem-128"},
		{"shielded_instance_config": [{"enable_secure_boot": false, "enable_integrity_monitoring": true}]},
	] {
		ids(pool({}, node_change)) == {"GKE-NODES"}
	}
	every change in [
		{"name": "other"},
		{"name_prefix": "other-"},
		{"name_prefix": "general"},
		{"project": "customer-a-shop-x1"},
		{"project": "customer-a-gken-x1"},
		{"autoscaling": [{"total_min_node_count": 3, "total_max_node_count": 90}]},
		{"management": [{"auto_repair": true, "auto_upgrade": false}]},
		{"network_config": [{"enable_private_nodes": false}]},
	] {
		ids(pool(change, {})) == {"GKE-NODES"}
	}
}

test_pool_by_prefix if {
	ids(t.rc("google_container_node_pool", object.union(object.remove(pool({}, {}).change.after, ["name"]), {"name_prefix": "general-"}))) == set()
}
