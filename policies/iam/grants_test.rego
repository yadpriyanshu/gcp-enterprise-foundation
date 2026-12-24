package foundation.iam_grants_test

import data.foundation.iam_grants
import data.lib.testing as t

ids(rc) := result if {
	result := t.ids(iam_grants.deny) with input as t.plan([rc])
		with data.grantable_roles as {"folders": ["roles/compute.viewer", "roles/dns.admin"], "projects": ["roles/logging.viewer"], "kms_project": ["roles/cloudkms.admin"], "logs_project": ["roles/logging.viewer", "roles/logging.bucketWriter"], "security_project": ["roles/secretmanager.admin"], "cost_project": ["roles/bigquery.user"], "cluster_project": ["roles/iam.serviceAccountUser", "roles/container.admin", "roles/container.defaultNodeServiceAccount", "roles/gkebackup.restoreAdmin", "roles/gkebackup.serviceAgent"], "backup_project": ["roles/gkebackup.crossProjectServiceAgent", "roles/gkebackup.serviceAgent", "roles/gkebackup.viewer"], "network_project": ["roles/container.hostServiceAgentUser"], "people": ["roles/compute.viewer", "roles/container.admin", "roles/gkebackup.restoreAdmin"]}
		with data.metadata as {"customer_id": "customer-a"}
		with data.spec as {"organization": {"organization_id": "1"}, "projects": {"id_suffix": "x1"}, "access": {"groups": {"auditors": "a@example.com"}}}
}

folder(role, member) := t.rc("google_folder_iam_member", {"role": role, "member": member})

account(name) := sprintf("serviceAccount:%s@customer-a-iden-x1.iam.gserviceaccount.com", [name])

test_approved if {
	ids(folder("roles/dns.admin", account("tf-apply-networking"))) == set()
	ids(folder("roles/compute.viewer", "group:a@example.com")) == set()
	ids(t.rc("google_project_iam_member", {"role": "roles/logging.viewer", "member": account("tf-plan-security")})) == set()
}

test_role_not_on_list if {
	ids(folder("roles/resourcemanager.folderAdmin", account("tf-apply-networking"))) == {"IAM-GRANT"}
	ids(folder("roles/logging.viewer", account("tf-apply-networking"))) == {"IAM-GRANT"}
	ids(t.rc_unknown("google_folder_iam_member", {"member": account("tf-apply-networking")}, {"role": true})) == {"IAM-GRANT"}
}

test_people_cannot_hold_deployer_roles if ids(folder("roles/dns.admin", "group:a@example.com")) == {"IAM-GRANT"}

test_unknown_members if {
	every member in [
		"group:other@example.com",
		"user:a@example.com",
		account("tf-apply-iam"),
		account("tf-apply-organization"),
		account("tf-apply-orgpolicy"),
		"serviceAccount:tf-apply-networking@customer-b-iden-x1.iam.gserviceaccount.com",
	] {
		ids(folder("roles/compute.viewer", member)) == {"IAM-GRANT"}
	}
}

writer(organization, project, role) := t.rc("google_project_iam_member", {
	"role": role,
	"project": project,
	"member": sprintf("serviceAccount:service-org-%s@gcp-sa-logging.iam.gserviceaccount.com", [organization]),
})

test_audit_log_writer if {
	ids(writer("1", "customer-a-logs-x1", "roles/logging.bucketWriter")) == set()
	ids(writer("2", "customer-a-logs-x1", "roles/logging.bucketWriter")) == {"IAM-GRANT"}
	ids(writer("1", "customer-a-kms-x1", "roles/logging.bucketWriter")) == {"IAM-GRANT"}
	ids(writer("1", "customer-a-logs-x1", "roles/logging.viewer")) == {"IAM-GRANT"}
}

test_missing_list_fails_closed if {
	"IAM-GRANT" in t.ids(iam_grants.deny) with input as t.plan([folder("roles/compute.viewer", "group:a@example.com")])
}

project(id, role) := t.rc("google_project_iam_member", {"project": id, "role": role, "member": account("tf-apply-security")})

test_security_project_has_its_own_list if {
	ids(project("customer-a-sec-x1", "roles/secretmanager.admin")) == set()
	ids(project("customer-a-kms-x1", "roles/secretmanager.admin")) == {"IAM-GRANT"}
	ids(project("customer-a-sec-x1", "roles/logging.viewer")) == {"IAM-GRANT"}
}

test_cost_project_has_its_own_list if {
	ids(project("customer-a-fin-x1", "roles/bigquery.user")) == set()
	ids(project("customer-a-logs-x1", "roles/bigquery.user")) == {"IAM-GRANT"}
	ids(project("customer-a-fin-x1", "roles/logging.viewer")) == {"IAM-GRANT"}
}

grant(key, role, member) := t.rc("google_project_iam_member", {"project": sprintf("customer-a-%s-x1", [key]), "role": role, "member": member})

test_only_the_gke_deployer_uses_accounts if {
	role := "roles/iam.serviceAccountUser"
	ids(grant("gkep", role, account("tf-apply-gke"))) == set()
	ids(grant("gkep", role, account("tf-plan-gke"))) == {"IAM-GRANT"}
	ids(grant("gkep", role, account("tf-apply-security"))) == {"IAM-GRANT"}
	ids(grant("gkep", role, "group:a@example.com")) == {"IAM-GRANT"}
	ids(grant("kms", role, account("tf-apply-gke"))) == {"IAM-GRANT"}
}

test_cluster_people_and_nodes if {
	ids(grant("gkep", "roles/container.admin", "group:a@example.com")) == set()
	ids(grant("logs", "roles/container.admin", "group:a@example.com")) == {"IAM-GRANT"}
	nodes := "serviceAccount:gke-nodes@customer-a-gkep-x1.iam.gserviceaccount.com"
	ids(grant("gkep", "roles/container.defaultNodeServiceAccount", nodes)) == set()
	ids(grant("gken", "roles/container.defaultNodeServiceAccount", nodes)) == {"IAM-GRANT"}
	ids(grant("gkep", "roles/container.admin", nodes)) == {"IAM-GRANT"}
}

test_cluster_agent_in_network_project if {
	role := "roles/container.hostServiceAgentUser"
	agent := "serviceAccount:service-1@container-engine-robot.iam.gserviceaccount.com"
	ids(grant("netp", role, agent)) == set()
	ids(grant("gkep", role, agent)) == {"IAM-GRANT"}
	ids(grant("netp", role, "user:a@example.com")) == {"IAM-GRANT"}
}

test_backup_agents if {
	backups := "serviceAccount:service-1@gcp-sa-gkebackup.iam.gserviceaccount.com"
	clusters := "serviceAccount:service-1@container-engine-robot.iam.gserviceaccount.com"
	ids(grant("gkep", "roles/gkebackup.serviceAgent", backups)) == set()
	ids(grant("bkup", "roles/gkebackup.serviceAgent", backups)) == set()
	ids(grant("bkup", "roles/gkebackup.crossProjectServiceAgent", clusters)) == set()
	ids(grant("logs", "roles/gkebackup.serviceAgent", backups)) == {"IAM-GRANT"}
	ids(grant("bkup", "roles/gkebackup.crossProjectServiceAgent", backups)) == {"IAM-GRANT"}
}

test_nobody_else_acts_as_a_backup_agent if {
	every member in [account("tf-apply-backup"), account("tf-apply-gke"), "group:a@example.com", "user:a@example.com"] {
		ids(grant("gkep", "roles/gkebackup.serviceAgent", member)) == {"IAM-GRANT"}
		ids(grant("bkup", "roles/gkebackup.crossProjectServiceAgent", member)) == {"IAM-GRANT"}
	}
}

test_only_people_restore if {
	ids(grant("gkep", "roles/gkebackup.restoreAdmin", "group:a@example.com")) == set()
	ids(grant("bkup", "roles/gkebackup.restoreAdmin", "group:a@example.com")) == {"IAM-GRANT"}
	ids(grant("gkep", "roles/gkebackup.restoreAdmin", account("tf-apply-backup"))) == {"IAM-GRANT"}
}

in_project(key, role, member) := t.rc("google_project_iam_member", {"project": sprintf("customer-a-%s-x1", [key]), "role": role, "member": member})

# Each list applies to its own project only, as GCP enforces through the role tag.
test_kms_admin_only_in_the_key_project if {
	ids(in_project("kms", "roles/cloudkms.admin", account("tf-apply-security"))) == set()
	ids(in_project("logs", "roles/cloudkms.admin", account("tf-apply-security"))) == {"IAM-GRANT"}
	ids(in_project("sec", "roles/cloudkms.admin", account("tf-apply-security"))) == {"IAM-GRANT"}
}

test_log_writer_roles_only_in_the_log_project if {
	ids(in_project("logs", "roles/logging.bucketWriter", "serviceAccount:service-org-1@gcp-sa-logging.iam.gserviceaccount.com")) == set()
	ids(in_project("kms", "roles/logging.bucketWriter", "serviceAccount:service-org-1@gcp-sa-logging.iam.gserviceaccount.com")) == {"IAM-GRANT"}
}

test_secret_admin_never_outside_the_security_project if {
	every key in ["logs", "kms", "fin", "gkep", "extra"] {
		ids(in_project(key, "roles/secretmanager.admin", account("tf-apply-security"))) == {"IAM-GRANT"}
	}
}
