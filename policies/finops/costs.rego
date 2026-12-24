# The budget must match customer.yaml, count the whole organization and keep telling the
# billing administrators. Cost data must stay complete and private. No exception is possible.
package foundation.costs

import data.lib.plan

project_id := sprintf("%s-fin-%s", [data.metadata.customer_id, data.spec.projects.id_suffix])

deny contains plan.result("COSTS", rc, sprintf("%s %s, must be %v", [path[count(path) - 1], plan.describe(rc, path), want])) if {
	some type, checks in required
	some path, want in checks
	some rc in plan.of_type({type})
	not plan.known_equals(rc, path, want)
}

amount := ["amount", 0, "specified_amount", 0]

required["google_billing_budget"] := {
	["billing_account"]: data.spec.organization.billing_account_id,
	["budget_filter", 0, "resource_ancestors"]: [sprintf("organizations/%s", [data.spec.organization.organization_id])],
	array.concat(amount, ["currency_code"]): data.spec.finops.currency,
	array.concat(amount, ["units"]): format_int(data.spec.finops.budget_amount, 10),
}

required["google_bigquery_dataset"] := {["project"]: project_id}

# The provider leaves the period empty in a plan when it is Google's default, a month.
deny contains plan.result("COSTS", rc, "must cover one calendar month") if {
	some rc in plan.of_type({"google_billing_budget"})
	not monthly(rc)
}

monthly(rc) if {
	path := ["budget_filter", 0, "calendar_period"]
	not plan.unknown(rc, path)
	plan.value(rc, path) in {null, "", "MONTH"}
}

# Each of these would leave part of the spending out.
deny contains plan.result("COSTS", rc, sprintf("%s narrows the budget", [key])) if {
	some rc in plan.of_type({"google_billing_budget"})
	some key in {"custom_period", "labels", "projects", "services", "subaccounts"}
	count(plan.value(rc, ["budget_filter", 0, key])) > 0
}

deny contains plan.result("COSTS", rc, sprintf("no email at %v of the budget", [threshold])) if {
	some rc in plan.of_type({"google_billing_budget"})
	some threshold in data.spec.finops.alert_thresholds
	not warns_at(rc, threshold)
}

warns_at(rc, threshold) if {
	some rule in plan.value(rc, ["threshold_rules"])
	rule.threshold_percent == threshold
	rule.spend_basis == "CURRENT_SPEND"
}

deny contains plan.result("COSTS", rc, "must keep telling the billing administrators") if {
	some rc in plan.of_type({"google_billing_budget"})
	some rule in plan.value(rc, ["all_updates_rule"])
	rule.disable_default_iam_recipients != false
}

deny contains plan.result("COSTS", rc, sprintf("%s would delete cost data", [key])) if {
	some rc in plan.of_type({"google_bigquery_dataset"})
	some key in {"default_partition_expiration_ms", "default_table_expiration_ms"}
	expires(rc, key)
}

expires(rc, key) if plan.value(rc, [key]) > 0

# Google manages who can open the dataset, and the iam root grants people access to the
# project. After creation the plan repeats the current entries, so only a change is refused.
deny contains plan.result("COSTS", rc, "access to the dataset must not be managed here") if {
	some rc in plan.of_type({"google_bigquery_dataset"})
	changes_access(rc)
}

changes_access(rc) if {
	wanted := {entry | some entry in plan.value(rc, ["access"])}
	wanted != {entry | some entry in object.get(rc.change, ["before", "access"], [])}
	count(wanted) > 0
}
