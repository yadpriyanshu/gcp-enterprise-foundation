package foundation.organization

import data.lib.plan

# Identity and policy resources that legitimately have no region.
global_types := {
	"google_iam_workload_identity_pool",
	"google_iam_workload_identity_pool_provider",
	"google_scc_v2_organization_notification_config",
}

deny contains {"msg": "[REGION] no allowed regions were supplied", "id": "REGION", "address": ""} if {
	not allowed_configured
}

allowed_configured if count(data.spec.regions.allowed) > 0

deny contains plan.result("REGION", rc, sprintf("%s %s, which is not an allowed region", [key, plan.describe(rc, [key])])) if {
	some rc in plan.resources
	not rc.type in global_types
	some key in {"location", "region", "zone"}
	placed(rc, key)
	not in_allowed_region(rc, key)
	not plan.excepted("gcp.resourceLocations", rc)
}

placed(rc, key) if plan.value(rc, [key]) != null

placed(rc, key) if plan.unknown(rc, [key])

in_allowed_region(rc, key) if {
	not plan.unknown(rc, [key])
	some region in data.spec.regions.allowed
	lower(plan.value(rc, [key])) in {region, sprintf("%s-a", [region]), sprintf("%s-b", [region]), sprintf("%s-c", [region])}
}

# A configurable dual-region bucket is named after its multi-region, such as ASIA. It is in
# allowed regions only if both of the regions that actually hold its data are allowed.
in_allowed_region(rc, "location") if {
	rc.type == "google_storage_bucket"
	not plan.unknown(rc, ["location"])
	upper(plan.value(rc, ["location"])) in {"ASIA", "EU", "US"}
	not plan.unknown(rc, ["custom_placement_config"])
	some config in plan.value(rc, ["custom_placement_config"])
	count(config.data_locations) == 2
	every data_location in config.data_locations {
		lower(data_location) in {region | some region in data.spec.regions.allowed}
		multi_region[split(lower(data_location), "-")[0]] == upper(plan.value(rc, ["location"]))
	}
}

multi_region := {"asia": "ASIA", "europe": "EU", "us": "US"}

required_labels := {"customer_id", "environment", "application", "cost_center", "owner"}

label_attribute := {
	"google_project": "labels",
	"google_storage_bucket": "labels",
	"google_kms_crypto_key": "labels",
	"google_bigquery_dataset": "labels",
	"google_container_cluster": "resource_labels",
}

deny contains plan.result("LABELS", rc, sprintf("label %s is missing or unknown", [label])) if {
	some rc in plan.resources
	attribute := label_attribute[rc.type]
	some label in required_labels
	not has_label(rc, attribute, label)
}

has_label(rc, attribute, label) if {
	not plan.unknown(rc, [attribute, label])
	text := plan.value(rc, [attribute, label])
	is_string(text)
	text != ""
}

deny contains plan.result("DELETION-PROTECTION", rc, sprintf("%s %s, must be %v", [concat(".", path), plan.describe(rc, path), want])) if {
	some rc in plan.resources
	[path, want] := protection[rc.type]
	not plan.known_equals(rc, path, want)
}

protection := {
	"google_bigquery_dataset": [["delete_contents_on_destroy"], false],
	"google_folder": [["deletion_protection"], true],
	"google_project": [["deletion_policy"], "PREVENT"],
	"google_storage_bucket": [["force_destroy"], false],
	"google_container_cluster": [["deletion_protection"], true],
	"google_sql_database_instance": [["deletion_protection"], true],
}

# Every project is paid for by the customer, from the account in their configuration.
deny contains plan.result("BILLING", rc, sprintf("billing_account %s, must be the customer's own", [plan.describe(rc, path)])) if {
	path := ["billing_account"]
	some rc in plan.of_type({"google_project"})
	not plan.known_equals(rc, path, data.spec.organization.billing_account_id)
}

deny contains plan.result("NET-DEFAULT", rc, sprintf("auto_create_network %s, must be false", [plan.describe(rc, path)])) if {
	path := ["auto_create_network"]
	some rc in plan.of_type({"google_project"})
	not plan.known_equals(rc, path, false)
}
