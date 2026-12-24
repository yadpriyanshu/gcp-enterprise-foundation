# Keys must rotate, and a mistaken destruction must be possible to undo.
package foundation.keys

import data.lib.plan

day := 86400

deny contains plan.result("KEY-ROTATION", rc, sprintf("rotation_period %s, must be 90 days or less", [plan.describe(rc, path)])) if {
	path := ["rotation_period"]
	some rc in plan.of_type({"google_kms_crypto_key"})
	not rotates(rc, path)
}

deny contains plan.result("KEY-DESTRUCTION", rc, sprintf("destroy_scheduled_duration %s, must be 30 days or more", [plan.describe(rc, path)])) if {
	path := ["destroy_scheduled_duration"]
	some rc in plan.of_type({"google_kms_crypto_key"})
	not can_be_undone(rc, path)
}

rotates(rc, path) if seconds(rc, path) <= 90 * day

can_be_undone(rc, path) if seconds(rc, path) >= 30 * day

seconds(rc, path) := to_number(trim_suffix(plan.value(rc, path), "s")) if not plan.unknown(rc, path)

# Each key has one purpose, and only Google's accounts for that purpose may use it.
deny contains plan.result("KEY-ACCESS", rc, sprintf("role %s and member %s, a combination that is not approved for this key", [plan.describe(rc, ["role"]), plan.describe(rc, ["member"])])) if {
	some rc in plan.of_type({"google_kms_crypto_key_iam_member"})
	not approved_use(rc)
}

approved_use(rc) if {
	some [region, name, services] in key_users
	key := sprintf("projects/%s-kms-%s/locations/%s/keyRings/foundation/cryptoKeys/%s", [data.metadata.customer_id, data.spec.projects.id_suffix, region, name])
	plan.known_equals(rc, ["crypto_key_id"], key)
	plan.known_equals(rc, ["role"], "roles/cloudkms.cryptoKeyEncrypterDecrypter")
	not plan.unknown(rc, ["member"])
	some service in services
	regex.match(sprintf(`^serviceAccount:service-[0-9]+@%s\.iam\.gserviceaccount\.com$`, [service]), plan.value(rc, ["member"]))
}

key_users := array.concat([[data.spec.regions.primary, "data", {"gcp-sa-secretmanager"}]], cluster_key_users)

default cluster_key_users := []

cluster_key_users := [
	[data.spec.regions.primary, "gke", {"container-engine-robot"}],
	[data.spec.regions.primary, "backup", {"container-engine-robot", "gcp-sa-gkebackup"}],
	[backup_region, "backup", {"container-engine-robot", "gcp-sa-gkebackup"}],
] if data.spec.gke.enabled

default backup_region := ""

backup_region := data.spec.backup.location if data.spec.backup.cross_region
