# Findings must be published in full, and secrets and images may be reached only by the
# accounts that customer.yaml names. No exception is possible.
package foundation.security_services

import data.lib.plan

findings_filter := `state = "ACTIVE" AND (severity = "HIGH" OR severity = "CRITICAL")`

security_project := project_id("sec")

project_id(key) := sprintf("%s-%s-%s", [data.metadata.customer_id, key, data.spec.projects.id_suffix])

deny contains plan.result("FINDINGS", rc, sprintf("%s %s, must be %s", [concat(".", [sprintf("%v", [part]) | some part in path]), plan.describe(rc, path), want])) if {
	some rc in plan.of_type({"google_scc_v2_organization_notification_config"})
	some [path, want] in [
		[["location"], "global"],
		[["organization"], data.spec.organization.organization_id],
		[["streaming_config", 0, "filter"], findings_filter],
	]
	not plan.known_equals(rc, path, want)
}

# The topic may be new, so its name can be unknown. A known one must be the customer's own.
deny contains plan.result("FINDINGS", rc, sprintf("pubsub_topic %s, which is outside the security project", [plan.describe(rc, path)])) if {
	path := ["pubsub_topic"]
	some rc in plan.of_type({"google_scc_v2_organization_notification_config"})
	not plan.unknown(rc, path)
	not startswith(plan.value(rc, path), sprintf("projects/%s/topics/", [security_project]))
}

deny contains plan.result("FINDINGS", rc, "may store messages outside the allowed regions") if {
	path := ["message_storage_policy", 0, "allowed_persistence_regions"]
	some rc in plan.of_type({"google_pubsub_topic"})
	not only_allowed_regions(rc, path)
}

only_allowed_regions(rc, path) if {
	not plan.unknown(rc, path)
	regions := {region | some region in plan.value(rc, path)}
	count(regions) > 0
	count(regions - {region | some region in data.spec.regions.allowed}) == 0
}

deny contains plan.result("SECRET-STORAGE", rc, "must be stored only in allowed regions") if {
	some rc in plan.of_type({"google_secret_manager_secret"})
	not stored_in_allowed_regions(rc)
}

stored_in_allowed_regions(rc) if {
	not plan.unknown(rc, ["replication"])
	replicas := plan.value(rc, ["replication", 0, "user_managed", 0, "replicas"])
	count(replicas) > 0
	every replica in replicas {
		replica.location in data.spec.regions.allowed
	}
}

deny contains plan.result("SECRET-STORAGE", rc, sprintf("deletion_protection %s, must be true", [plan.describe(rc, path)])) if {
	path := ["deletion_protection"]
	some rc in plan.of_type({"google_secret_manager_secret"})
	not plan.known_equals(rc, path, true)
}

deny contains plan.result("IMAGE-TAGS", rc, "tags must be immutable") if {
	some rc in plan.of_type({"google_artifact_registry_repository"})
	not plan.known_equals(rc, ["docker_config", 0, "immutable_tags"], true)
}

deny contains plan.result("SERVICE-ACCESS", rc, sprintf("role %s and member %s, a combination that is not in customer.yaml", [plan.describe(rc, ["role"]), plan.describe(rc, ["member"])])) if {
	some type, name in {"google_secret_manager_secret_iam_member": "secret_id", "google_artifact_registry_repository_iam_member": "repository"}
	some rc in plan.of_type({type})
	not access_configured(rc, type, name)
}

access_configured(rc, type, name) if {
	plan.known_equals(rc, ["project"], security_project)
	some grant in configured_access[type]
	refers_to(rc, name, grant.name)
	plan.known_equals(rc, ["role"], grant.role)
	plan.known_equals(rc, ["member"], grant.member)
}

# The provider stores the short name at first and the full name after the first apply.
refers_to(rc, name, wanted) if plan.known_equals(rc, [name], wanted)

refers_to(rc, name, wanted) if {
	not plan.unknown(rc, [name])
	parts := split(plan.value(rc, [name]), "/")
	array.slice(parts, 0, 2) == ["projects", security_project]
	parts[count(parts) - 1] == wanted
	parts[count(parts) - 2] in {"secrets", "repositories"}
}

configured_access["google_secret_manager_secret_iam_member"] contains grant if {
	some name, secret in data.spec.security.secrets
	some reader in secret.readers
	grant := {"name": name, "role": "roles/secretmanager.secretAccessor", "member": account(reader)}
}

configured_access["google_secret_manager_secret_iam_member"] contains grant if {
	some name, _ in data.spec.security.secrets
	member := sprintf("group:%s", [data.spec.access.groups.security_admins])
	grant := {"name": name, "role": "roles/secretmanager.secretVersionAdder", "member": member}
}

configured_access["google_artifact_registry_repository_iam_member"] contains grant if {
	some key, role in {"readers": "roles/artifactregistry.reader", "writers": "roles/artifactregistry.writer"}
	some name, repository in data.spec.security.image_repositories
	some user in repository[key]
	grant := {"name": name, "role": role, "member": account(user)}
}

# Nodes pull images from every repository of the customer.
configured_access["google_artifact_registry_repository_iam_member"] contains grant if {
	some environment, key in {"prod": "gkep", "nonprod": "gken"}
	data.spec.gke.enabled
	environment in data.spec.gke.environments
	some name, _ in data.spec.security.image_repositories
	member := sprintf("serviceAccount:gke-nodes@%s.iam.gserviceaccount.com", [project_id(key)])
	grant := {"name": name, "role": "roles/artifactregistry.reader", "member": member}
}

account(user) := sprintf("serviceAccount:%s@%s.iam.gserviceaccount.com", [user.account, project_id(user.project)])
