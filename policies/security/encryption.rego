# GCP encrypts stored data by default. This rule requires a customer-managed key
# where the data classification calls for one.
package foundation.security

import data.lib.plan

key_path := {
	"google_storage_bucket": ["encryption", 0, "default_kms_key_name"],
	"google_bigquery_dataset": ["default_encryption_configuration", 0, "kms_key_name"],
}

deny contains plan.result("CMEK", rc, sprintf("sensitive data needs a customer-managed key; the key %s", [plan.describe(rc, path)])) if {
	some rc in plan.resources
	path := key_path[rc.type]
	sensitive(rc)
	not has_key(rc, path)
}

sensitive(rc) if plan.value(rc, ["labels", "data_classification"]) in {"confidential", "restricted"}

sensitive(rc) if plan.unknown(rc, ["labels", "data_classification"])

has_key(rc, path) if {
	not plan.unknown(rc, path)
	startswith(plan.value(rc, path), "projects/")
}
