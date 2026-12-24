package foundation.iam_test

import data.foundation.iam
import data.lib.testing as t

ids(rc) := result if {
	result := t.ids(iam.deny) with input as t.plan([rc])
}

grant(member, role) := t.rc("google_project_iam_member", {"member": member, "role": role})

sa := "serviceAccount:x@example-project.iam.gserviceaccount.com"

test_ordinary_grant if ids(grant(sa, "roles/viewer")) == set()

# IAM-01, offline half.
test_public if {
	every member in ["allUsers", "allAuthenticatedUsers"] {
		ids(grant(member, "roles/viewer")) == {"IAM-PUBLIC"}
	}
}

test_public_in_binding if {
	ids(t.rc("google_storage_bucket_iam_binding", {"members": [sa, "allUsers"], "role": "roles/viewer"})) == {"IAM-PUBLIC"}
}

test_unknown_member if {
	ids(t.rc_unknown("google_project_iam_member", {"role": "roles/viewer"}, {"member": true})) == {"IAM-PUBLIC"}
}

test_unknown_member_in_binding if {
	rc := t.rc_unknown("google_project_iam_binding", {"members": [sa, null], "role": "roles/viewer"}, {"members": [false, true]})
	ids(rc) == {"IAM-PUBLIC"}
}

test_basic_roles if {
	every role in ["roles/owner", "roles/editor", null] {
		ids(grant(sa, role)) == {"IAM-BASIC-ROLE"}
	}
}

test_unknown_role if {
	ids(t.rc_unknown("google_project_iam_member", {"member": sa}, {"role": true})) == {"IAM-BASIC-ROLE"}
}

test_authoritative if ids(t.rc("google_project_iam_policy", {})) == {"IAM-AUTHORITATIVE"}

# IAM-02, offline half.
test_key if ids(t.rc("google_service_account_key", {})) == {"IAM-SA-KEY"}

test_key_cannot_be_excepted if {
	t.ids(iam.deny) == {"IAM-SA-KEY"} with input as t.plan([t.rc("google_service_account_key", {"project": "example-project"})])
		with data.exceptions as t.exception("iam.disableServiceAccountKeyCreation", "2027-04-10")
		with time.now_ns as t.now
}

test_custom_role if {
	ids(t.rc("google_project_iam_custom_role", {"permissions": ["storage.objects.get"]})) == set()
	ids(t.rc("google_project_iam_custom_role", {"permissions": ["storage.*"]})) == {"IAM-WILDCARD"}
	ids(t.rc_unknown("google_project_iam_custom_role", {}, {"permissions": true})) == {"IAM-WILDCARD"}
}

provider(condition) := t.rc("google_iam_workload_identity_pool_provider", {"attribute_condition": condition})

strict := "assertion.repository_id == '1' && assertion.repository_owner_id == '2'"

test_wif_strict if ids(provider(strict)) == set()

test_wif_weak if {
	every condition in [
		null,
		"",
		"assertion.repository_owner == 'example-org'",
		"assertion.repository_id == '1'",
		concat(" || ", [strict, "true"]),
		sprintf("!(%s)", [strict]),
	] {
		ids(provider(condition)) == {"WIF-CONDITION"}
	}
}

test_wif_unknown if {
	ids(t.rc_unknown("google_iam_workload_identity_pool_provider", {}, {"attribute_condition": true})) == {"WIF-CONDITION"}
}
