package foundation.terraform_test

import data.foundation.terraform
import data.lib.testing as t

approved := ["google_project"]

critical := ["google_project"]

ids(plan) := result if {
	result := t.ids(terraform.deny) with input as plan
		with data.approved_resource_types as approved
		with data.critical_resource_types as critical
}

project := t.rc("google_project", {"project_id": "p"})

test_valid_plan if ids(t.plan([project])) == set()

test_empty_input if ids({}) == {"PLAN-INVALID", "PLAN-INCOMPLETE"}

test_errored_plan if ids(object.union(t.plan([]), {"errored": true})) == {"PLAN-INVALID"}

test_targeted_plan if ids(object.union(t.plan([]), {"complete": false})) == {"PLAN-INCOMPLETE"}

test_unapproved_type if ids(t.plan([t.rc("google_compute_instance", {})])) == {"TYPE-UNAPPROVED"}

# Without the list, nothing is approved.
test_missing_list_fails_closed if {
	t.ids(terraform.deny) == {"TYPE-UNAPPROVED"} with input as t.plan([project])
		with data.approved_resource_types as []
}

test_delete if ids(t.plan([t.deleted("google_project")])) == {"CRITICAL-DELETE"}

test_replace if ids(t.plan([t.with_actions(project, ["delete", "create"])])) == {"CRITICAL-DELETE"}

test_replace_create_first if ids(t.plan([t.with_actions(project, ["create", "delete"])])) == {"CRITICAL-DELETE"}

test_update if ids(t.plan([t.with_actions(project, ["update"])])) == set()

nested(resource) := object.union(t.plan([]), {"configuration": {"root_module": {"module_calls": {"a": {"module": {"resources": [resource]}}}}}})

test_provisioner if {
	resource := {"mode": "managed", "type": "terraform_data", "provisioners": [{"type": "local-exec"}]}
	ids(nested(resource)) == {"CODE-EXECUTION"}
}

test_external_data if ids(nested({"mode": "data", "type": "external"})) == {"CODE-EXECUTION"}

test_ordinary_data if ids(nested({"mode": "data", "type": "google_project"})) == set()

destroy(addresses, expires_on) := [object.union(item, {"control": "foundation.destructiveChange", "addresses": addresses}) | some item in t.exception("foundation.destructiveChange", expires_on)]

with_exceptions(plan, exceptions) := result if {
	result := t.ids(terraform.deny) with input as plan
		with data.approved_resource_types as approved
		with data.critical_resource_types as critical
		with data.exceptions as exceptions
		with time.now_ns as t.now
}

# Decommissioning is possible, but only for the exact address and only while approved.
test_approved_destruction if {
	gone := t.plan([t.deleted("google_project")])
	with_exceptions(gone, destroy(["module.outer.google_project.this"], "2027-04-10")) == set()
	with_exceptions(gone, destroy(["module.outer.google_project.other"], "2027-04-10")) == {"CRITICAL-DELETE"}
	with_exceptions(gone, destroy(["module.outer.google_project.this"], "2027-01-31")) == {"CRITICAL-DELETE"}
	with_exceptions(gone, t.exception("storage.publicAccessPrevention", "2027-04-10")) == {"CRITICAL-DELETE"}
}
