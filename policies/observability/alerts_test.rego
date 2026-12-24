package foundation.alerts_test

import data.foundation.alerts
import data.lib.testing as t

ids(rc) := t.ids(results(rc))

results(rc) := result if {
	result := alerts.deny with input as t.plan([rc])
		with data.metadata as {"customer_id": "customer-a"}
		with data.alerts as {
			"deleted": {"filter": `logName:"projects/{customer}-logs-{suffix}"`},
			"emergency": {"filter": "email=({break_glass})"},
			"stopped": {"filter": "x", "silence": "75600s"},
		}
		with data.spec as {
			"organization": {"organization_id": "1"},
			"regions": {"primary": "asia-south1"},
			"projects": {"id_suffix": "x1"},
			"access": {"break_glass_accounts": ["b@example.com", "a@example.com"]},
			"monitoring": {"alert_emails": ["alerts@example.com"]},
			"finops": {"alert_emails": ["finance@example.com"]},
		}
}

metric(change) := t.rc("google_logging_metric", object.union(
	{
		"name": "foundation-deleted",
		"filter": `logName:"projects/customer-a-logs-x1"`,
		"bucket_name": "projects/customer-a-logs-x1/locations/asia-south1/buckets/audit",
		"disabled": false,
	},
	change,
))

test_metric if {
	ids(metric({})) == set()
	ids(metric({"name": "foundation-emergency", "filter": `email=("a@example.com" OR "b@example.com")`})) == set()
	every change in [
		{"filter": "severity=ERROR"},
		{"name": "other"},
		{"disabled": true},
		{"bucket_name": "projects/customer-a-logs-x1/locations/asia-south1/buckets/_Default"},
	] {
		ids(metric(change)) == {"ALERTS"}
	}
}

threshold := {"comparison": "COMPARISON_GT", "threshold_value": 0, "duration": "0s"}

good := {
	"enabled": true,
	"project": "customer-a-logs-x1",
	"notification_channels": ["c"],
	"conditions": [{"condition_threshold": [threshold], "condition_absent": []}],
}

alert(change) := t.rc("google_monitoring_alert_policy", object.union(good, change))

test_alert if {
	ids(alert({})) == set()
	ids(alert({"conditions": [{"condition_threshold": [], "condition_absent": [{"duration": "1s"}]}]})) == set()
	every change in [
		{"enabled": false},
		{"project": "customer-b-logs-x1"},
		{"notification_channels": []},
		{"conditions": [{"condition_threshold": [object.union(threshold, {"threshold_value": 100})], "condition_absent": []}]},
		{"conditions": []},
	] {
		ids(alert(change)) == {"ALERTS"}
	}
}

on(key) := sprintf(`metric.type="logging.googleapis.com/user/foundation-%s" AND resource.type="logging_bucket"`, [key])

event(key) := alert({"conditions": [{
	"condition_threshold": [object.union(threshold, {"filter": on(key)})],
	"condition_absent": [],
}]})

silence(key, wait) := alert({"conditions": [{
	"condition_threshold": [],
	"condition_absent": [{"filter": on(key), "duration": wait}],
}]})

test_kind if {
	ids(event("deleted")) == set()
	ids(silence("stopped", "75600s")) == set()
	ids(silence("deleted", "75600s")) == {"ALERTS"}
	ids(event("stopped")) == {"ALERTS"}
	ids(silence("stopped", "82000s")) == {"ALERTS"}
}

test_new_addresses_are_unknown if {
	after := object.remove(good, ["notification_channels"])
	ids(t.rc_unknown("google_monitoring_alert_policy", after, {"notification_channels": true})) == set()
	listed := object.union(good, {"notification_channels": [null]})
	ids(t.rc_unknown("google_monitoring_alert_policy", listed, {"notification_channels": [true]})) == set()
	ids(t.rc_unknown("google_monitoring_alert_policy", after, {"notification_channels": []})) == {"ALERTS"}
}

channel(change) := t.rc("google_monitoring_notification_channel", object.union(
	{"enabled": true, "project": "customer-a-logs-x1", "type": "email", "labels": {"email_address": "alerts@example.com"}},
	change,
))

test_address if {
	ids(channel({})) == set()
	ids(channel({"labels": {"email_address": "someone@else.example"}})) == {"ALERTS"}
	ids(channel({"type": "webhook_tokenauth"})) == {"ALERTS"}
	ids(channel({"enabled": false})) == {"ALERTS"}
	ids(channel({"project": "customer-b-logs-x1"})) == {"ALERTS"}

	# Budget emails have their own project and list.
	finance := {"labels": {"email_address": "finance@example.com"}}
	ids(channel(object.union(finance, {"project": "customer-a-fin-x1"}))) == set()
	ids(channel(finance)) == {"ALERTS"}
	ids(channel({"project": "customer-a-fin-x1"})) == {"ALERTS"}
}

test_place if {
	ids(t.rc("google_monitoring_monitored_project", {"metrics_scope": "customer-a-logs-x1"})) == set()
	ids(t.rc("google_monitoring_monitored_project", {"metrics_scope": "other"})) == {"ALERTS"}
	ids(t.rc("google_monitoring_dashboard", {"project": "other"})) == {"ALERTS"}
}
