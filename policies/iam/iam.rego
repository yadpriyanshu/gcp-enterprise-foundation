package foundation.iam

import data.lib.plan

public := {"allUsers", "allAuthenticatedUsers"}

basic_roles := {"roles/owner", "roles/editor"}

grants contains rc if {
	some rc in plan.resources
	regex.match(`_iam_(member|binding)$`, rc.type)
}

deny contains plan.result("IAM-PUBLIC", rc, "grants access to everyone") if {
	some rc in grants
	some member in members(rc)
	member in public
}

deny contains plan.result("IAM-PUBLIC", rc, "member is unknown until apply, so it cannot be checked") if {
	some rc in grants
	member_unknown(rc)
}

members(rc) := {plan.value(rc, ["member"])} if endswith(rc.type, "_member")

members(rc) := {m | some m in plan.value(rc, ["members"])} if endswith(rc.type, "_binding")

member_unknown(rc) if plan.unknown(rc, ["member"])

member_unknown(rc) if plan.unknown(rc, ["members"])

member_unknown(rc) if {
	some unknown in rc.change.after_unknown.members
	unknown == true
}

deny contains plan.result("IAM-BASIC-ROLE", rc, sprintf("role %s", [plan.describe(rc, ["role"])])) if {
	some rc in grants
	not role_acceptable(rc)
}

role_acceptable(rc) if {
	not plan.unknown(rc, ["role"])
	role := plan.value(rc, ["role"])
	is_string(role)
	not role in basic_roles
}

# These replace a whole policy, which can silently remove access that others manage.
deny contains plan.result("IAM-AUTHORITATIVE", rc, "replaces an entire IAM policy; use member grants") if {
	some rc in plan.resources
	endswith(rc.type, "_iam_policy")
}

deny contains plan.result("IAM-SA-KEY", rc, "service account keys are prohibited") if {
	some rc in plan.of_type({"google_service_account_key"})
}

custom_roles := {"google_project_iam_custom_role", "google_organization_iam_custom_role"}

deny contains plan.result("IAM-WILDCARD", rc, sprintf("custom role includes %s", [permission])) if {
	some rc in plan.of_type(custom_roles)
	some permission in plan.value(rc, ["permissions"])
	contains(permission, "*")
}

deny contains plan.result("IAM-WILDCARD", rc, "custom role permissions are unknown until apply") if {
	some rc in plan.of_type(custom_roles)
	plan.unknown(rc, ["permissions"])
}

# A provider without a tenant condition would trust every GitHub repository.
deny contains plan.result("WIF-CONDITION", rc, "must require numeric repository and owner IDs") if {
	some rc in plan.of_type({"google_iam_workload_identity_pool_provider"})
	not strict_condition(rc)
}

strict_condition(rc) if {
	not plan.unknown(rc, ["attribute_condition"])
	condition := plan.value(rc, ["attribute_condition"])
	regex.match(`assertion\.repository_id == '[0-9]+'`, condition)
	regex.match(`assertion\.repository_owner_id == '[0-9]+'`, condition)

	# An alternative branch would let a token avoid the checks above.
	not contains(condition, "||")
	not contains(condition, "?")
	not contains(condition, "!(")
}
