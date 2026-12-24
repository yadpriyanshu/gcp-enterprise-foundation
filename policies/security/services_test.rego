package foundation.security_services_test

import data.foundation.security_services
import data.lib.testing as t

ids(rc) := result if {
	result := t.ids(security_services.deny) with input as t.plan([rc])
		with data.metadata as {"customer_id": "customer-a"}
		with data.spec as {
			"organization": {"organization_id": "1"},
			"regions": {"allowed": ["asia-south1"]},
			"projects": {"id_suffix": "x1"},
			"access": {"groups": {"security_admins": "sec@example.com"}},
			"security": {
				"secrets": {"pay": {"readers": [{"project": "shop", "account": "app"}]}, "vpn": {"readers": []}},
				"image_repositories": {"apps": {"readers": [{"project": "shop", "account": "run"}], "writers": []}},
			},
			"gke": {"enabled": true, "environments": ["prod"]},
		}
}

notice(change) := t.rc("google_scc_v2_organization_notification_config", object.union(
	{"organization": "1", "location": "global", "pubsub_topic": "projects/customer-a-sec-x1/topics/f", "streaming_config": [{"filter": security_services.findings_filter}]},
	change,
))

test_findings if {
	ids(notice({})) == set()
	ids(notice({"location": "eu"})) == {"FINDINGS"}
	ids(notice({"organization": "2"})) == {"FINDINGS"}
	ids(notice({"streaming_config": [{"filter": `severity = "LOW"`}]})) == {"FINDINGS"}
	ids(notice({"pubsub_topic": "projects/other/topics/f"})) == {"FINDINGS"}
}

topic(regions) := t.rc("google_pubsub_topic", {"message_storage_policy": [{"allowed_persistence_regions": regions}]})

test_topic if {
	ids(topic(["asia-south1"])) == set()
	ids(topic(["asia-south1", "us-central1"])) == {"FINDINGS"}
	ids(t.rc("google_pubsub_topic", {"message_storage_policy": []})) == {"FINDINGS"}
}

secret(replication, protected) := t.rc("google_secret_manager_secret", {"replication": [replication], "deletion_protection": protected})

regional(location) := {"auto": [], "user_managed": [{"replicas": [{"location": location}]}]}

test_secret if {
	ids(secret(regional("asia-south1"), true)) == set()
	ids(secret(regional("asia-south1"), false)) == {"SECRET-STORAGE"}
	ids(secret(regional("us-central1"), true)) == {"SECRET-STORAGE"}
	ids(secret({"auto": [{}], "user_managed": []}, true)) == {"SECRET-STORAGE"}
}

test_tags if {
	ids(t.rc("google_artifact_registry_repository", {"docker_config": [{"immutable_tags": true}]})) == set()
	ids(t.rc("google_artifact_registry_repository", {"docker_config": []})) == {"IMAGE-TAGS"}
}

secret_grant(name, role, member) := t.rc("google_secret_manager_secret_iam_member", {"project": "customer-a-sec-x1", "secret_id": name, "role": role, "member": member})

app := "serviceAccount:app@customer-a-shop-x1.iam.gserviceaccount.com"

test_secret_access if {
	reader := "roles/secretmanager.secretAccessor"
	adder := "roles/secretmanager.secretVersionAdder"
	ids(secret_grant("pay", reader, app)) == set()
	ids(secret_grant("projects/customer-a-sec-x1/secrets/pay", reader, app)) == set()
	ids(secret_grant("projects/other/secrets/pay", reader, app)) == {"SERVICE-ACCESS"}
	ids(secret_grant("projects/customer-a-sec-x1/secrets/vpn", reader, app)) == {"SERVICE-ACCESS"}
	ids(secret_grant("vpn", adder, "group:sec@example.com")) == set()
	ids(secret_grant("vpn", reader, app)) == {"SERVICE-ACCESS"}
	ids(secret_grant("pay", "roles/secretmanager.admin", app)) == {"SERVICE-ACCESS"}
	ids(secret_grant("pay", reader, "group:sec@example.com")) == {"SERVICE-ACCESS"}
	ids(secret_grant("pay", reader, "allUsers")) == {"SERVICE-ACCESS"}
}

test_image_access if {
	run := "serviceAccount:run@customer-a-shop-x1.iam.gserviceaccount.com"
	grant := {"project": "customer-a-sec-x1", "repository": "apps", "role": "roles/artifactregistry.reader", "member": run}
	ids(t.rc("google_artifact_registry_repository_iam_member", grant)) == set()
	ids(t.rc("google_artifact_registry_repository_iam_member", object.union(grant, {"role": "roles/artifactregistry.writer"}))) == {"SERVICE-ACCESS"}
}

nodes(key, role) := t.rc("google_artifact_registry_repository_iam_member", {
	"project": "customer-a-sec-x1",
	"repository": "apps",
	"role": role,
	"member": sprintf("serviceAccount:gke-nodes@customer-a-%s-x1.iam.gserviceaccount.com", [key]),
})

test_nodes_pull_images if {
	ids(nodes("gkep", "roles/artifactregistry.reader")) == set()
	ids(nodes("gkep", "roles/artifactregistry.writer")) == {"SERVICE-ACCESS"}
	ids(nodes("gken", "roles/artifactregistry.reader")) == {"SERVICE-ACCESS"}
}
