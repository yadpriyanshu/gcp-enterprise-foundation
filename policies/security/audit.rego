# Audit logs must reach the customer's own log project, complete, and stay there. No
# exception is possible. Deleting the sink or the bucket is blocked by CRITICAL-DELETE.
package foundation.audit

import data.lib.plan

minimum_days := 365

# The only accepted filter. A narrower one would drop entries without anyone noticing.
audit_filter := `logName:"/logs/cloudaudit.googleapis.com%2F"`

sinks := plan.of_type({"google_logging_organization_sink"})

deny contains plan.result("AUDIT-LOG", rc, sprintf("%s %s, must be %v", [key, plan.describe(rc, [key]), want])) if {
	some rc in sinks
	some key, want in {"include_children": true, "disabled": false, "filter": audit_filter}
	not plan.known_equals(rc, [key], want)
}

deny contains plan.result("AUDIT-LOG", rc, "intercepting would take logs away from the projects that wrote them") if {
	some rc in sinks
	not off(rc, "intercept_children")
}

deny contains plan.result("AUDIT-LOG", rc, "exclusions would drop audit logs") if {
	some rc in sinks
	not off(rc, "exclusions")
}

deny contains plan.result("AUDIT-LOG", rc, sprintf("destination %s, which is not the customer's audit log project", [plan.describe(rc, path)])) if {
	path := ["destination"]
	some rc in sinks
	not own_destination(rc, path)
}

deny contains plan.result("AUDIT-LOG", rc, sprintf("retention_days %s, must be at least %d", [plan.describe(rc, path), minimum_days])) if {
	path := ["retention_days"]
	some rc in plan.of_type({"google_logging_project_bucket_config"})
	not kept_long_enough(rc, path)
}

off(rc, key) if {
	not plan.unknown(rc, [key])
	plan.value(rc, [key]) in {null, false, []}
}

own_destination(rc, path) if {
	not plan.unknown(rc, path)
	project := sprintf("%s-logs-%s", [data.metadata.customer_id, data.spec.projects.id_suffix])
	startswith(plan.value(rc, path), sprintf("logging.googleapis.com/projects/%s/locations/", [project]))
}

kept_long_enough(rc, path) if {
	not plan.unknown(rc, path)
	plan.value(rc, path) >= minimum_days
}
