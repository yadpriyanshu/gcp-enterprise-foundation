# Backups must match customer.yaml, hold everything and stay in the backup project. No
# exception is possible. Deleting a plan or channel is blocked by CRITICAL-DELETE.
package foundation.backup

import data.lib.plan

settings := data.spec.backup

project_id(key) := sprintf("%s-%s-%s", [data.metadata.customer_id, key, data.spec.projects.id_suffix])

default location := ""

location := settings.location if settings.cross_region

location := data.spec.regions.primary if not object.get(settings, "cross_region", false)

targets := {"STANDARD": 1440, "BUSINESS": 240, "CRITICAL": 60}

clusters[environment] := {"project": project_id(key), "key": key, "id": id} if {
	some environment, key in {"prod": "gkep", "nonprod": "gken"}
	environment in data.spec.gke.environments
	id := sprintf("projects/%s/locations/%s/clusters/%s", [project_id(key), data.spec.gke.location, environment])
}

deny contains plan.result("BACKUP", rc, sprintf("%s %s, must be %v", [concat(".", [part | some part in path; is_string(part)]), plan.describe(rc, path), want])) if {
	some rc in plan.of_type({"google_gke_backup_backup_plan"})
	some path, want in required
	not plan.known_equals(rc, path, want)
}

required := {
	["project"]: project_id("bkup"),
	["location"]: location,
	["deactivated"]: false,
	["backup_schedule", 0, "paused"]: false,
	["backup_schedule", 0, "rpo_config", 0, "target_rpo_minutes"]: targets[settings.profile],
	["retention_policy", 0, "backup_retain_days"]: settings.retention_days,
	["retention_policy", 0, "backup_delete_lock_days"]: object.get(settings, "delete_lock_days", 7),
	["backup_config", 0, "all_namespaces"]: true,
	["backup_config", 0, "include_volume_data"]: true,
	["backup_config", 0, "include_secrets"]: true,
	["backup_config", 0, "permissive_mode"]: false,
	["backup_config", 0, "encryption_key", 0, "gcp_kms_encryption_key"]: sprintf("projects/%s/locations/%s/keyRings/foundation/cryptoKeys/backup", [project_id("kms"), location]),
}

deny contains plan.result("BACKUP", rc, sprintf("cluster %s, which is not the cluster of this plan", [plan.describe(rc, ["cluster"])])) if {
	some rc in plan.of_type({"google_gke_backup_backup_plan"})
	not own_cluster(rc)
}

own_cluster(rc) if {
	some environment, cluster in clusters
	plan.known_equals(rc, ["name"], environment)
	plan.known_equals(rc, ["cluster"], cluster.id)
}

# A channel decides which other project may receive a backup or its content.
deny contains plan.result("BACKUP", rc, "would let backups go to a project that is not approved for them") if {
	some rc in plan.of_type({"google_gke_backup_backup_channel", "google_gke_backup_restore_channel"})
	not approved_channel(rc)
}

approved_channel(rc) if {
	rc.type == "google_gke_backup_backup_channel"
	some cluster in clusters
	plan.known_equals(rc, ["project"], cluster.project)
	leads_to(rc, "bkup")
}

approved_channel(rc) if {
	rc.type == "google_gke_backup_restore_channel"
	plan.known_equals(rc, ["project"], project_id("bkup"))
	some environment, cluster in clusters
	plan.known_equals(rc, ["name"], environment)
	leads_to(rc, cluster.key)
}

leads_to(rc, key) if plan.known_equals(rc, ["destination_project"], sprintf("projects/%s", [project_id(key)]))

# The module sends the project number, which the plan's own input links to the project.
leads_to(rc, key) if {
	number := input.variables.interfaces.value.projects.project_numbers[key]
	plan.known_equals(rc, ["destination_project"], sprintf("projects/%s", [number]))
}

# Google may answer with the project number, and then reports the ID separately.
leads_to(rc, key) if {
	regex.match(`^projects/[0-9]+$`, plan.value(rc, ["destination_project"]))
	plan.known_equals(rc, ["destination_project_id"], project_id(key))
}

# Profiles that a business depends on must keep retention locked.
deny contains plan.result("BACKUP", rc, sprintf("retention of a %s plan must be locked", [settings.profile])) if {
	settings.profile in {"BUSINESS", "CRITICAL"}
	some rc in plan.of_type({"google_gke_backup_backup_plan"})
	not plan.known_equals(rc, ["retention_policy", 0, "locked"], true)
}
