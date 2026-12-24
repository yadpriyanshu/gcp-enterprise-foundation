package foundation.costs_test

import data.foundation.costs
import data.lib.testing as t

ids(rc) := t.ids(result) if {
	result := costs.deny with input as t.plan([rc])
		with data.metadata as {"customer_id": "customer-a"}
		with data.spec as {
			"organization": {"organization_id": "1", "billing_account_id": "A"},
			"projects": {"id_suffix": "x1"},
			"finops": {"budget_amount": 3000, "currency": "INR", "alert_thresholds": [0.5, 1]},
		}
}

filter := {"calendar_period": "MONTH", "resource_ancestors": ["organizations/1"], "projects": null, "custom_period": []}

rule(threshold, basis) := {"threshold_percent": threshold, "spend_basis": basis}

rules := [rule(0.5, "CURRENT_SPEND"), rule(1, "CURRENT_SPEND"), rule(1, "FORECASTED_SPEND")]

budget(change) := t.rc("google_billing_budget", object.union(
	{
		"billing_account": "A",
		"amount": [{"specified_amount": [{"currency_code": "INR", "units": "3000"}]}],
		"budget_filter": [filter],
		"threshold_rules": rules,
		"all_updates_rule": [],
	},
	change,
))

test_budget if {
	ids(budget({})) == set()
	ids(budget({"all_updates_rule": [{"disable_default_iam_recipients": false}]})) == set()
	ids(budget({"budget_filter": [object.union(filter, {"calendar_period": null})]})) == set()
	every change in [
		{"billing_account": "B"},
		{"amount": [{"specified_amount": [{"currency_code": "USD", "units": "3000"}]}]},
		{"amount": [{"specified_amount": [{"currency_code": "INR", "units": "9000000"}]}]},
		{"amount": [{"last_period_amount": true, "specified_amount": []}]},
		{"budget_filter": [object.union(filter, {"projects": ["projects/1"]})]},
		{"budget_filter": [object.union(filter, {"calendar_period": "YEAR"})]},
		{"budget_filter": [object.union(filter, {"resource_ancestors": ["folders/1"]})]},
		{"budget_filter": []},
		{"threshold_rules": [rule(1, "CURRENT_SPEND")]},
		{"threshold_rules": [rule(0.5, "FORECASTED_SPEND"), rule(1, "CURRENT_SPEND")]},
		{"threshold_rules": []},
		{"all_updates_rule": [{"disable_default_iam_recipients": true}]},
	] {
		ids(budget(change)) == {"COSTS"}
	}
}

dataset(change) := t.rc("google_bigquery_dataset", object.union({"project": "customer-a-fin-x1"}, change))

owner := {"role": "OWNER", "user_by_email": "billing-export-bigquery@system.gserviceaccount.com"}

test_dataset if {
	ids(dataset({})) == set()
	every change in [
		{"project": "customer-a-shop-x1"},
		{"default_table_expiration_ms": 3600000},
		{"default_partition_expiration_ms": 3600000},
		{"access": [{"role": "READER", "special_group": "allAuthenticatedUsers"}]},
	] {
		ids(dataset(change)) == {"COSTS"}
	}
}

test_access_that_google_added_is_left_alone if {
	current := dataset({"access": [owner]})
	ids(object.union(current, {"change": {"actions": ["update"], "before": {"access": [owner]}}})) == set()
	ids(object.union(current, {"change": {"actions": ["update"], "before": {"access": []}}})) == {"COSTS"}
}
