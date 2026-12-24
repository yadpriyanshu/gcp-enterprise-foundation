# Limits folder and project grants to the approved roles and to known members. GCP enforces
# the same role lists on the IAM deployer through the conditions set by bootstrap.
package foundation.iam_grants

import data.lib.plan

list_for(rc) := "folders" if rc.type == "google_folder_iam_member"

list_for(rc) := "kms_project" if {
	rc.type == "google_project_iam_member"
	in_project(rc, {"kms"})
}

list_for(rc) := "logs_project" if {
	rc.type == "google_project_iam_member"
	in_project(rc, {"logs"})
}

list_for(rc) := "security_project" if {
	rc.type == "google_project_iam_member"
	in_project(rc, {"sec"})
}

list_for(rc) := "cost_project" if {
	rc.type == "google_project_iam_member"
	in_project(rc, {"fin"})
}

list_for(rc) := "cluster_project" if {
	rc.type == "google_project_iam_member"
	in_project(rc, {"gkep", "gken"})
}

list_for(rc) := "network_project" if {
	rc.type == "google_project_iam_member"
	in_project(rc, {"netp", "netn"})
}

list_for(rc) := "backup_project" if {
	rc.type == "google_project_iam_member"
	in_project(rc, {"bkup"})
}

list_for(rc) := "projects" if {
	rc.type == "google_project_iam_member"
	not in_project(rc, {"kms", "logs", "sec", "fin", "gkep", "gken", "netp", "netn", "bkup"})
}

in_project(rc, keys) if {
	some key in keys
	plan.known_equals(rc, ["project"], project_id(key))
}

project_id(key) := sprintf("%s-%s-%s", [data.metadata.customer_id, key, data.spec.projects.id_suffix])

grants := plan.of_type({"google_folder_iam_member", "google_project_iam_member"})

deny contains plan.result("IAM-GRANT", rc, sprintf("role %s, which this pipeline may not grant here", [plan.describe(rc, ["role"])])) if {
	some rc in grants
	not role_approved(rc)
}

deny contains plan.result("IAM-GRANT", rc, sprintf("member %s, which is not a later deployment account, the audit log writer or a configured group with a suitable role", [plan.describe(rc, ["member"])])) if {
	some rc in grants
	not member_approved(rc)
}

role_approved(rc) if {
	some role in data.grantable_roles[list_for(rc)]
	plan.known_equals(rc, ["role"], role)
}

member_approved(rc) if {
	some email in data.spec.access.groups
	plan.known_equals(rc, ["member"], sprintf("group:%s", [email]))
	some role in data.grantable_roles.people
	plan.known_equals(rc, ["role"], role)
}

# Google's account that writes the organization's audit logs into the log project.
member_approved(rc) if {
	plan.known_equals(rc, ["member"], sprintf("serviceAccount:service-org-%s@gcp-sa-logging.iam.gserviceaccount.com", [data.spec.organization.organization_id]))
	plan.known_equals(rc, ["project"], sprintf("%s-logs-%s", [data.metadata.customer_id, data.spec.projects.id_suffix]))
	some role in {"roles/logging.bucketWriter", "roles/logging.logWriter"}
	plan.known_equals(rc, ["role"], role)
}

# Nodes write logs and metrics to the project of their own cluster.
member_approved(rc) if {
	some key in {"gkep", "gken"}
	plan.known_equals(rc, ["project"], project_id(key))
	plan.known_equals(rc, ["role"], "roles/container.defaultNodeServiceAccount")
	plan.known_equals(rc, ["member"], sprintf("serviceAccount:gke-nodes@%s.iam.gserviceaccount.com", [project_id(key)]))
}

# Google's account for clusters, in the project that holds their network.
member_approved(rc) if {
	plan.known_equals(rc, ["role"], "roles/container.hostServiceAgentUser")
	google_account(rc, "container-engine-robot")
}

# Google's accounts that make and restore backups.
member_approved(rc) if {
	some role, service in service_agent_roles
	plan.known_equals(rc, ["role"], role)
	google_account(rc, service)
}

google_account(rc, service) if {
	not plan.unknown(rc, ["member"])
	regex.match(sprintf(`^serviceAccount:service-[0-9]+@%s\.iam\.gserviceaccount\.com$`, [service]), plan.value(rc, ["member"]))
}

# These two are far wider than their names suggest, so no deployment account may hold them.
service_agent_roles := {"roles/gkebackup.crossProjectServiceAgent": "container-engine-robot", "roles/gkebackup.serviceAgent": "gcp-sa-gkebackup"}

deny contains plan.result("IAM-GRANT", rc, "only Google's own account may hold this role") if {
	some rc in grants
	some role, service in service_agent_roles
	plan.value(rc, ["role"]) == role
	not google_account(rc, service)
}

# Restoring can overwrite a running cluster, so a person must do it.
deny contains plan.result("IAM-GRANT", rc, "a deployment account may not restore backups") if {
	some rc in grants
	plan.value(rc, ["role"]) == "roles/gkebackup.restoreAdmin"
	not startswith(plan.value(rc, ["member"]), "group:")
}

# Roles that only one deployment account may hold.
sole_holder := {
	"roles/binaryauthorization.policyEditor": "security",
	"roles/container.clusterAdmin": "gke",
	"roles/iam.serviceAccountUser": "gke",
}

deny contains plan.result("IAM-GRANT", rc, sprintf("only tf-apply-%s may hold this role", [function])) if {
	some rc in grants
	some role, function in sole_holder
	plan.value(rc, ["role"]) == role
	not plan.known_equals(rc, ["member"], sprintf("serviceAccount:tf-apply-%s@%s.iam.gserviceaccount.com", [function, project_id("iden")]))
}

# The organization, organization policy and IAM deployers are absent on purpose: their access
# comes only from bootstrap, so no pipeline can extend it.
member_approved(rc) if {
	some kind in {"apply", "plan"}
	some function in {"security", "networking", "observability", "finops", "gke", "backup"}
	account := sprintf("tf-%s-%s@%s-iden-%s.iam.gserviceaccount.com", [kind, function, data.metadata.customer_id, data.spec.projects.id_suffix])
	plan.known_equals(rc, ["member"], sprintf("serviceAccount:%s", [account]))
}
