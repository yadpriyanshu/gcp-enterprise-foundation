package foundation.org_policy_test

import data.foundation.org_policy
import data.lib.testing as t

controls := {
	"storage.publicAccessPrevention": {"exceptable": true, "constraint": "storage.publicAccessPrevention", "rule": "enforce"},
	"compute.vmExternalIpAccess": {"exceptable": true, "constraint": "compute.vmExternalIpAccess", "rule": "deny_all"},
	"gcp.resourceLocations": {"exceptable": true, "constraint": "gcp.resourceLocations", "rule": "allowed_regions"},
	"iam.keys": {"exceptable": false, "constraint": "iam.managed.keys", "rule": "enforce"},
	"foundation.other": {"exceptable": false},
}

spec := {
	"organization": {"organization_id": "1", "directory_customer_id": "C01"},
	"regions": {"allowed": ["asia-south1", "asia-south2"]},
}

policy(parent, constraint, rule) := object.union(
	t.rc("google_org_policy_policy", {
		"name": sprintf("%s/policies/%s", [parent, constraint]),
		"parent": parent,
		"spec": [{"inherit_from_parent": null, "reset": null, "rules": [rule]}],
	}),
	{"address": sprintf("policy[%q]", [constraint])},
)

enforce := {"enforce": "TRUE", "deny_all": "", "allow_all": null, "values": [], "condition": []}

regions(values) := {"values": [{"allowed_values": values, "denied_values": null}], "condition": []}

good := {
	"public": policy("organizations/1", "storage.publicAccessPrevention", enforce),
	"ip": policy("organizations/1", "compute.vmExternalIpAccess", {"deny_all": "TRUE"}),
	"regions": policy("organizations/1", "gcp.resourceLocations", regions(["in:asia-south2-locations", "in:asia-south1-locations"])),
	"keys": policy("organizations/1", "iam.managed.keys", enforce),
}

run(changes, exceptions) := result if {
	result := t.ids(org_policy.deny) with input as t.plan(changes)
		with data.controls as controls
		with data.spec as spec
		with data.exceptions as exceptions
		with time.now_ns as t.now
}

with_change(change) := run([rc | some rc in object.union(good, change)], [])

blocked := {"ORG-POLICY"}

test_complete_baseline if with_change({}) == set()

# Values as the provider reports them once the policy exists.
test_existing_policy_has_short_name if {
	after := {
		"name": "iam.managed.keys",
		"parent": "organizations/1",
		"spec": [{"inherit_from_parent": false, "reset": false, "rules": [object.union(enforce, {"allow_all": "", "parameters": ""})]}],
	}
	with_change({"keys": t.with_actions(t.rc("google_org_policy_policy", after), ["no-op"])}) == set()
	other := object.union(after, {"name": "organizations/2/policies/iam.managed.keys"})
	with_change({"keys": t.rc("google_org_policy_policy", other)}) == blocked
}

test_other_roots_are_unaffected if run([t.rc("google_folder", {})], []) == set()

test_left_out_or_removed if {
	run([rc | some name, rc in good; name != "keys"], []) == blocked
	with_change({"keys": t.deleted("google_org_policy_policy")}) == blocked
	run([t.deleted("google_org_policy_policy")], []) == blocked
}

test_weakened if {
	every rule in [
		{"enforce": "FALSE"},
		{"enforce": "TRUE", "condition": [{"expression": "false"}]},
		{"enforce": "TRUE", "parameters": "{}"},
		{},
	] {
		with_change({"keys": policy("organizations/1", "iam.managed.keys", rule)}) == blocked
	}
	every values in [["in:us-locations"], ["in:asia-south1-locations"], ["in:asia-south1-locations", "in:asia-south2-locations", "in:us-locations"]] {
		with_change({"regions": policy("organizations/1", "gcp.resourceLocations", regions(values))}) == blocked
	}
	with_change({"ip": policy("organizations/1", "compute.vmExternalIpAccess", {"allow_all": "TRUE"})}) == blocked
}

test_two_rules_reset_or_no_spec if {
	every specs in [
		[],
		[{"reset": true, "rules": [enforce]}],
		[{"rules": [enforce, {"enforce": "FALSE"}]}],
	] {
		changed := object.union(good.keys, {"change": {"after": {"spec": specs}}})
		with_change({"keys": changed}) == blocked
	}
}

test_unknown_name if {
	changed := object.union(good.keys, {"change": {"after_unknown": {"name": true}}})
	with_change({"keys": changed}) == blocked
}

test_wrong_organization if {
	with_change({"keys": policy("organizations/2", "iam.managed.keys", enforce)}) == blocked
}

test_extra_policy_is_blocked if {
	with_change({"extra": policy("organizations/1", "example.unknown", enforce)}) == blocked
	with_change({"extra": policy("projects/example-project", "iam.managed.keys", {"enforce": "FALSE"})}) == blocked
}

lifted(constraint, rule) := [rc | some rc in object.union(good, {"x": policy("projects/example-project", constraint, rule)})]

test_exceptions if {
	off := lifted("storage.publicAccessPrevention", {"enforce": "FALSE"})
	run(off, t.exception("storage.publicAccessPrevention", "2027-04-10")) == set()
	run(off, t.exception("storage.publicAccessPrevention", "2027-01-31")) == blocked
	run(off, t.exception("compute.vmExternalIpAccess", "2027-04-10")) == blocked

	# An exception to a list constraint never lifts it completely.
	open := lifted("compute.vmExternalIpAccess", {"allow_all": "TRUE"})
	run(open, t.exception("compute.vmExternalIpAccess", "2027-04-10")) == blocked

	never := lifted("iam.managed.keys", {"enforce": "FALSE"})
	run(never, t.exception("iam.keys", "2027-04-10")) == blocked
}

test_missing_baseline_fails_closed if {
	"ORG-POLICY" in t.ids(org_policy.deny) with input as t.plan([good.keys]) with data.spec as spec
}

named(control, values) := [object.union(item, {"allowed_values": values}) | some item in t.exception(control, "2027-04-10")]

instance := "projects/example-project/zones/asia-south1-a/instances/bastion"

test_list_exception_adds_only_its_values if {
	one := lifted("compute.vmExternalIpAccess", {"values": [{"allowed_values": [instance], "denied_values": null}], "condition": []})
	inherit := [object.union(rc, {"change": {"after": {"spec": [{"inherit_from_parent": false, "reset": null, "rules": rc.change.after.spec[0].rules}]}}}) | some rc in one]
	run(inherit, named("compute.vmExternalIpAccess", [instance])) == set()

	# More than was approved, or the approved value without the exception record.
	two := lifted("compute.vmExternalIpAccess", {"values": [{"allowed_values": [instance, "projects/example-project/zones/asia-south1-a/instances/other"], "denied_values": null}], "condition": []})
	run(two, named("compute.vmExternalIpAccess", [instance])) == blocked
	run(inherit, t.exception("compute.vmExternalIpAccess", "2027-04-10")) == blocked
}

test_region_exception_keeps_the_baseline_regions if {
	extra := ["in:asia-south1-locations", "in:asia-south2-locations", "in:asia-east1-locations"]
	wider := [object.union(rc, {"change": {"after": {"spec": [{"inherit_from_parent": false, "reset": null, "rules": rc.change.after.spec[0].rules}]}}}) | some rc in lifted("gcp.resourceLocations", regions(extra))]
	run(wider, named("gcp.resourceLocations", ["in:asia-east1-locations"])) == set()

	only := [object.union(rc, {"change": {"after": {"spec": [{"inherit_from_parent": false, "reset": null, "rules": rc.change.after.spec[0].rules}]}}}) | some rc in lifted("gcp.resourceLocations", regions(["in:asia-east1-locations"]))]
	run(only, named("gcp.resourceLocations", ["in:asia-east1-locations"])) == blocked
}
