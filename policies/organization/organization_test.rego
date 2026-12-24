package foundation.organization_test

import data.foundation.organization
import data.lib.testing as t

ids(rc) := result if {
	result := t.ids(organization.deny) with input as t.plan([rc])
		with data.spec.regions.allowed as ["asia-south1", "asia-south2"]
		with data.spec.organization.billing_account_id as "A-1"
}

labels := {
	"customer_id": "customer-a",
	"environment": "prod",
	"application": "foundation",
	"cost_center": "platform",
	"owner": "platform-team",
}

good := {"project": "example-project", "location": "ASIA-SOUTH1", "labels": labels, "force_destroy": false}

bucket(change) := t.rc("google_storage_bucket", object.union(good, change))

test_compliant if ids(bucket({})) == set()

test_region if {
	every location in ["US", "us-central1", "asia-south10"] {
		ids(bucket({"location": location})) == {"REGION"}
	}
	ids(t.rc("google_compute_disk", {"zone": "asia-south1-a"})) == set()
	ids(t.rc("google_compute_disk", {"zone": "us-central1-a"})) == {"REGION"}
}

test_region_unknown if ids(t.rc_unknown("google_storage_bucket", good, {"location": true})) == {"REGION"}

test_no_allowed_regions_fails_closed if {
	"REGION" in t.ids(organization.deny) with input as t.plan([])
}

test_region_exception if {
	t.ids(organization.deny) == set() with input as t.plan([bucket({"location": "US"})])
		with data.spec.regions.allowed as ["asia-south1"]
		with data.exceptions as t.exception("gcp.resourceLocations", "2027-04-10")
		with time.now_ns as t.now
}

test_labels if {
	ids(bucket({"labels": {"owner": ""}})) == {"LABELS"}
	ids(t.rc("google_storage_bucket", object.remove(good, ["labels"]))) == {"LABELS"}
	ids(t.rc_unknown("google_storage_bucket", good, {"labels": true})) == {"LABELS"}
}

test_deletion_protection if {
	ids(bucket({"force_destroy": true})) == {"DELETION-PROTECTION"}
	ids(t.rc("google_sql_database_instance", {"deletion_protection": false})) == {"DELETION-PROTECTION"}
	ids(t.rc("google_folder", {})) == {"DELETION-PROTECTION"}
	ids(t.rc_unknown("google_folder", {}, {"deletion_protection": true})) == {"DELETION-PROTECTION"}
}

project(change) := t.rc("google_project", object.union(
	{"labels": labels, "deletion_policy": "PREVENT", "auto_create_network": false, "billing_account": "A-1"},
	change,
))

test_project if {
	ids(project({})) == set()
	ids(project({"deletion_policy": "DELETE"})) == {"DELETION-PROTECTION"}
	ids(project({"auto_create_network": true})) == {"NET-DEFAULT"}
	ids(project({"billing_account": "B-2"})) == {"BILLING"}
	ids(project({"billing_account": null})) == {"BILLING"}
}

test_dual_region_bucket_needs_both_regions_allowed if {
	ids(bucket({"location": "ASIA", "custom_placement_config": [{"data_locations": ["ASIA-SOUTH1", "ASIA-SOUTH2"]}]})) == set()
	ids(bucket({"location": "ASIA", "custom_placement_config": [{"data_locations": ["ASIA-SOUTH1", "ASIA-EAST1"]}]})) == {"REGION"}
	ids(bucket({"location": "ASIA"})) == {"REGION"}
	ids(bucket({"location": "US", "custom_placement_config": [{"data_locations": ["ASIA-SOUTH1", "ASIA-SOUTH2"]}]})) == {"REGION"}
	ids(bucket({"location": "ASIA", "custom_placement_config": []})) == {"REGION"}
}
