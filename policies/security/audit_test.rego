package foundation.audit_test

import data.foundation.audit
import data.lib.testing as t

ids(rc) := result if {
	result := t.ids(audit.deny) with input as t.plan([rc])
		with data.metadata as {"customer_id": "customer-a"}
		with data.spec as {"projects": {"id_suffix": "x1"}}
}

good := {
	"include_children": true,
	"intercept_children": null,
	"disabled": false,
	"exclusions": [],
	"filter": audit.audit_filter,
	"destination": "logging.googleapis.com/projects/customer-a-logs-x1/locations/asia-south1/buckets/audit",
}

sink(change) := t.rc("google_logging_organization_sink", object.union(good, change))

test_complete_sink if ids(sink({})) == set()

test_weakened_sink if {
	every change in [
		{"include_children": false},
		{"intercept_children": true},
		{"disabled": true},
		{"exclusions": [{"name": "x", "filter": "severity<ERROR"}]},
		{"filter": "logName:activity"},
		{"destination": "logging.googleapis.com/projects/attacker/locations/asia-south1/buckets/audit"},
		{"destination": "logging.googleapis.com/projects/customer-a-logs-x1-evil/locations/asia-south1/buckets/audit"},
		{"destination": "storage.googleapis.com/customer-a-logs-x1"},
	] {
		ids(sink(change)) == {"AUDIT-LOG"}
	}
}

test_unknown_sink_settings if {
	every key in object.keys(good) {
		ids(t.rc_unknown("google_logging_organization_sink", object.remove(good, [key]), {key: true})) == {"AUDIT-LOG"}
	}
}

test_retention if {
	bucket := "google_logging_project_bucket_config"
	ids(t.rc(bucket, {"retention_days": 365})) == set()
	ids(t.rc(bucket, {"retention_days": 364})) == {"AUDIT-LOG"}
	ids(t.rc(bucket, {})) == {"AUDIT-LOG"}
	ids(t.rc_unknown(bucket, {}, {"retention_days": true})) == {"AUDIT-LOG"}
}
