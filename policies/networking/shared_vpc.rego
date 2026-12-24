# Keeps networks private, observable and shared only as the customer configured.
package foundation.shared_vpc

import data.lib.plan

deny contains plan.result("NET-SUBNET", rc, sprintf("private_ip_google_access %s, must be true", [plan.describe(rc, path)])) if {
	path := ["private_ip_google_access"]
	some rc in plan.of_type({"google_compute_subnetwork"})
	not plan.known_equals(rc, path, true)
}

deny contains plan.result("NET-SUBNET", rc, "has no flow logs") if {
	some rc in plan.of_type({"google_compute_subnetwork"})
	not flow_logs(rc)
}

flow_logs(rc) if {
	not plan.unknown(rc, ["log_config"])
	plan.value(rc, ["log_config", 0, "flow_sampling"]) > 0
}

deny contains plan.result("NET-DNS-PUBLIC", rc, sprintf("visibility %s, must be private", [plan.describe(rc, path)])) if {
	path := ["visibility"]
	some rc in plan.of_type({"google_dns_managed_zone"})
	not plan.known_equals(rc, path, "private")
}

host_projects := {sprintf("%s-%s-%s", [data.metadata.customer_id, key, data.spec.projects.id_suffix]) | some key in {"netp", "netn"}}

deny contains plan.result("NET-SHARING", rc, sprintf("%s %s, which is not one of the customer's network projects", [key, plan.describe(rc, [key])])) if {
	some type, key in {
		"google_compute_shared_vpc_host_project": "project",
		"google_compute_shared_vpc_service_project": "host_project",
		"google_compute_subnetwork_iam_member": "project",
	}
	some rc in plan.of_type({type})
	not known_in(rc, [key], host_projects)
}

# Sharing goes only to projects that customer.yaml gives a subnet.
sharing_projects contains project_id(key) if {
	some key, project in data.spec.projects.additional
	count(project.subnets) > 0
}

sharing_projects contains project_id(cluster_keys[environment]) if {
	data.spec.gke.enabled
	some environment in data.spec.gke.environments
}

deny contains plan.result("NET-SHARING", rc, sprintf("service_project %s, which has no subnet in customer.yaml", [plan.describe(rc, path)])) if {
	path := ["service_project"]
	some rc in plan.of_type({"google_compute_shared_vpc_service_project"})
	not known_in(rc, path, sharing_projects)
}

# Production projects stay off the non-production network, and the reverse.
deny contains plan.result("NET-SHARING", rc, "joins a project to the network of another environment") if {
	some rc in plan.of_type({"google_compute_shared_vpc_service_project"})
	some key, project in data.spec.projects.additional
	plan.value(rc, ["service_project"]) == project_id(key)
	not plan.known_equals(rc, ["host_project"], project_id(host_keys[project.environment]))
}

deny contains plan.result("NET-SHARING", rc, "joins a cluster to the network of another environment") if {
	some rc in plan.of_type({"google_compute_shared_vpc_service_project"})
	some environment, key in cluster_keys
	plan.value(rc, ["service_project"]) == project_id(key)
	not plan.known_equals(rc, ["host_project"], project_id(host_keys[environment]))
}

host_keys := {"prod": "netp", "nonprod": "netn"}

cluster_keys := {"prod": "gkep", "nonprod": "gken"}

project_id(key) := sprintf("%s-%s-%s", [data.metadata.customer_id, key, data.spec.projects.id_suffix])

deny contains plan.result("NET-SHARING", rc, sprintf("role %s, must be roles/compute.networkUser", [plan.describe(rc, path)])) if {
	path := ["role"]
	some rc in plan.of_type({"google_compute_subnetwork_iam_member"})
	not plan.known_equals(rc, path, "roles/compute.networkUser")
}

deny contains plan.result("NET-SHARING", rc, sprintf("member %s, which is not a project's Google account", [plan.describe(rc, path)])) if {
	path := ["member"]
	some rc in plan.of_type({"google_compute_subnetwork_iam_member"})
	not project_account(rc, path)
}

project_account(rc, path) if {
	not plan.unknown(rc, path)
	regex.match(`^serviceAccount:[0-9]+@cloudservices\.gserviceaccount\.com$`, plan.value(rc, path))
}

# Google's cluster accounts need the subnet made for clusters, and no other.
project_account(rc, path) if {
	data.spec.gke.enabled
	not plan.unknown(rc, path)
	regex.match(`^serviceAccount:service-[0-9]+@container-engine-robot\.iam\.gserviceaccount\.com$`, plan.value(rc, path))
	not plan.unknown(rc, ["subnetwork"])
	regex.match(`(^|/)gke$`, plan.value(rc, ["subnetwork"]))
}

known_in(rc, path, allowed) if {
	not plan.unknown(rc, path)
	plan.value(rc, path) in allowed
}
