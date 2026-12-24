# Alerts must match baselines/alerts.yaml, reach the addresses in customer.yaml and stay in
# the customer's own project. No exception is possible. Deleting an alert or its metric is
# blocked by CRITICAL-DELETE.
package foundation.alerts

import data.lib.plan

logs_project := project_id("logs")

project_id(key) := sprintf("%s-%s-%s", [data.metadata.customer_id, key, data.spec.projects.id_suffix])

placeholders := {
	"{customer}": data.metadata.customer_id,
	"{suffix}": data.spec.projects.id_suffix,
	"{organization}": data.spec.organization.organization_id,
	"{break_glass}": concat(" OR ", [sprintf("%q", [email]) | some email in sort(object.get(data.spec, ["access", "break_glass_accounts"], []))]),
}

audit_bucket := sprintf("projects/%s/locations/%s/buckets/audit", [logs_project, data.spec.regions.primary])

# A misspelled or renamed metric has no baseline, so it is refused as well.
deny contains plan.result("ALERTS", rc, "filter or name differs from baselines/alerts.yaml") if {
	some rc in plan.of_type({"google_logging_metric"})
	not from_baseline(rc)
}

from_baseline(rc) if {
	some key, alert in data.alerts
	plan.known_equals(rc, ["name"], sprintf("foundation-%s", [key]))
	plan.known_equals(rc, ["filter"], strings.replace_n(placeholders, alert.filter))
}

deny contains plan.result("ALERTS", rc, sprintf("%s %s, must be %v", [path[0], plan.describe(rc, path), want])) if {
	some type, checks in required
	some path, want in checks
	some rc in plan.of_type({type})
	not plan.known_equals(rc, path, want)
}

required["google_logging_metric"] := {["bucket_name"]: audit_bucket, ["disabled"]: false}

required["google_monitoring_alert_policy"] := {["enabled"]: true, ["project"]: logs_project}

required["google_monitoring_notification_channel"] := {
	["enabled"]: true,
	["type"]: "email",
}

required["google_monitoring_monitored_project"] := {["metrics_scope"]: logs_project}

required["google_monitoring_dashboard"] := {["project"]: logs_project}

deny contains plan.result("ALERTS", rc, "must fire on a single event, or when data is missing") if {
	some rc in plan.of_type({"google_monitoring_alert_policy"})
	not fires(rc)
}

fires(rc) if fires_on_event(rc)

fires_on_event(rc) if {
	path := ["conditions", 0, "condition_threshold", 0]
	plan.known_equals(rc, array.concat(path, ["comparison"]), "COMPARISON_GT")
	plan.known_equals(rc, array.concat(path, ["threshold_value"]), 0)
	plan.known_equals(rc, array.concat(path, ["duration"]), "0s")
}

fires(rc) if {
	not plan.unknown(rc, ["conditions"])
	count(plan.value(rc, ["conditions", 0, "condition_absent"])) == 1
}

# An alert that waits for silence stays quiet when the event happens, and the reverse. Each
# alert on log entries must therefore be of the kind that the baseline gives it.
deny contains plan.result("ALERTS", rc, sprintf("must be of the kind that baselines/alerts.yaml gives %s", [key])) if {
	some rc in plan.of_type({"google_monitoring_alert_policy"})
	some key, alert in data.alerts
	watches(rc, key)
	not right_kind(rc, alert)
}

watches(rc, key) if {
	some kind in ["condition_threshold", "condition_absent"]
	filter := plan.value(rc, ["conditions", 0, kind, 0, "filter"])
	contains(filter, sprintf("/user/foundation-%s\"", [key]))
}

right_kind(rc, alert) if {
	not alert.silence
	fires_on_event(rc)
}

right_kind(rc, alert) if plan.known_equals(rc, ["conditions", 0, "condition_absent", 0, "duration"], alert.silence)

# New addresses have no ID yet, so an unknown list is accepted. An empty one is known.
deny contains plan.result("ALERTS", rc, "would tell nobody") if {
	path := ["notification_channels"]
	some rc in plan.of_type({"google_monitoring_alert_policy"})
	not has_channels(rc, path)
}

has_channels(rc, path) if plan.unknown(rc, path)

has_channels(rc, path) if count(object.get(rc.change.after_unknown, path, [])) > 0

has_channels(rc, path) if count(plan.value(rc, path)) > 0

deny contains plan.result("ALERTS", rc, sprintf("address %s, which is not configured for project %v", [plan.describe(rc, path), plan.value(rc, ["project"])])) if {
	path := ["labels", "email_address"]
	some rc in plan.of_type({"google_monitoring_notification_channel"})
	not configured_address(rc, path)
}

configured_address(rc, path) if {
	some project, emails in {
		logs_project: data.spec.monitoring.alert_emails,
		project_id("fin"): object.get(data.spec, ["finops", "alert_emails"], []),
	}
	plan.known_equals(rc, ["project"], project)
	some email in emails
	plan.known_equals(rc, path, email)
}
