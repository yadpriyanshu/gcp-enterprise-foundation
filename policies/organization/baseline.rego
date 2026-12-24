# Compares organization policies in the plan with the mandatory baseline. This does not
# trust the Terraform code: it recomputes what each policy must be.
package foundation.org_policy

import data.lib.plan

kind := "google_org_policy_policy"

organization := sprintf("organizations/%s", [data.spec.organization.organization_id])

changes contains rc if {
	some rc in input.resource_changes
	rc.type == kind
}

policies := plan.of_type({kind})

# Covers a policy that is weakened, replaced, removed or simply left out.
deny contains finding(name, sprintf("%s must be enforced for the whole organization", [control.constraint])) if {
	count(changes) > 0
	some name, control in data.controls
	control.constraint
	not enforced(control)
}

deny contains finding("", "the baseline was not supplied") if {
	count(changes) > 0
	not baseline_supplied
}

baseline_supplied if {
	some control in data.controls
	control.constraint
}

# Anything set below the organization replaces the baseline there.
deny contains plan.result("ORG-POLICY", rc, "is not part of the baseline or an approved exception") if {
	some rc in policies
	not baseline_policy(rc)
	not approved(rc)
}

baseline_policy(rc) if {
	some control in data.controls
	at(rc, organization, control)
}

enforced(control) if {
	some rc in policies
	at(rc, organization, control)
	effect(rc) == wanted(control)
}

approved(rc) if {
	some name, control in data.controls
	control.exceptable == true
	some item in data.exceptions
	item.control == name
	at(rc, item.scope, control)
	plan.in_force(item)
	effect(rc) == relaxed(control, item)
}

# The provider reports the full name for a new policy and the short one for an existing policy.
at(rc, parent, control) if {
	plan.known_equals(rc, ["parent"], parent)
	some name in {sprintf("%s/policies/%s", [parent, control.constraint]), control.constraint}
	plan.known_equals(rc, ["name"], name)
}

# Undefined, and so never equal to anything, unless there is exactly one unconditional rule.
effect(rc) := result if {
	[spec] := rc.change.after.spec
	object.get(spec, "reset", false) != true
	[rule] := spec.rules
	count(list(rule, "condition")) == 0
	object.get(rule, "parameters", null) in {null, ""}
	result := {
		"inherit": object.get(spec, "inherit_from_parent", null) == true,
		"on": {key | some key in {"enforce", "deny_all", "allow_all"}; rule[key] == "TRUE"},
		"allowed": {value | some values in list(rule, "values"); some value in list(values, "allowed_values")},
		"denied": {value | some values in list(rule, "values"); some value in list(values, "denied_values")},
	}
}

list(object_, key) := value if {
	value := object.get(object_, key, [])
	is_array(value)
}

list(object_, key) := [] if object.get(object_, key, []) == null

expect(on, allowed) := {"inherit": false, "on": on, "allowed": allowed, "denied": set()}

wanted(control) := expect({"enforce"}, set()) if control.rule == "enforce"

wanted(control) := expect({"deny_all"}, set()) if control.rule == "deny_all"

wanted(control) := expect(set(), {value | some value in control.values}) if control.rule == "allow"

wanted(control) := expect(set(), {sprintf("in:%s-locations", [region]) | some region in data.spec.regions.allowed}) if {
	control.rule == "allowed_regions"
}

wanted(control) := expect(set(), {sprintf("is:%s", [data.spec.organization.directory_customer_id])}) if {
	control.rule == "own_directory"
}

wanted(control) := expect(set(), {sprintf("tf-apply-gke@%s-iden-%s.iam.gserviceaccount.com", [data.metadata.customer_id, data.spec.projects.id_suffix])}) if {
	control.rule == "gke_deployer"
}

relaxed(control, _) := expect(set(), set()) if control.rule == "enforce"

# A list constraint keeps the baseline values and adds only those that were approved. It is
# never lifted completely, so allow_all never matches.
relaxed(control, item) := expect(set(), wanted(control).allowed | {value | some value in object.get(item, "allowed_values", [])}) if {
	control.rule != "enforce"
	count(object.get(item, "allowed_values", [])) > 0
}

finding(address, text) := {"msg": sprintf("[ORG-POLICY] %s: %s", [address, text]), "id": "ORG-POLICY", "address": address}
