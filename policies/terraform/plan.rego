# Whether the input can be trusted at all, and what may run during plan or apply.
package foundation.terraform

import data.lib.plan

deny contains invalid("PLAN-INVALID", "input is not Terraform plan JSON") if not is_string(input.format_version)

deny contains invalid("PLAN-INVALID", "the plan ended with an error") if input.errored != false

deny contains invalid("PLAN-INVALID", "the plan does not say whether it ended with an error") if {
	not "errored" in object.keys(input)
}

# Targeted and deferred plans leave changes out, so they cannot be judged.
deny contains invalid("PLAN-INCOMPLETE", "the plan is partial or does not say it is complete") if {
	object.get(input, "complete", false) != true
}

deny contains plan.result("TYPE-UNAPPROVED", rc, sprintf("%s is not an approved resource type", [rc.type])) if {
	some rc in plan.resources
	not rc.type in data.approved_resource_types
}

deny contains invalid("CODE-EXECUTION", sprintf("%s runs arbitrary commands", [name])) if {
	walk(object.get(input, "configuration", {}), [_, node])
	is_object(node)
	some provisioner in node.provisioners
	name := sprintf("provisioner %s", [provisioner.type])
}

deny contains invalid("CODE-EXECUTION", sprintf("data source %s is not allowed", [node.type])) if {
	walk(object.get(input, "configuration", {}), [_, node])
	is_object(node)
	node.mode == "data"
	node.type in {"external", "http"}
}

# Covers replacement as well as deletion. Decommissioning needs an approved, unexpired
# exception that names the exact address, as well as the reviewed change itself.
deny contains {
	"msg": sprintf("[CRITICAL-DELETE] %s: would delete or replace a protected resource", [rc.address]),
	"id": "CRITICAL-DELETE",
	"address": rc.address,
} if {
	some rc in input.resource_changes
	rc.mode == "managed"
	some action in rc.change.actions
	action in {"delete", "forget"}
	rc.type in data.critical_resource_types
	not destruction_approved(rc)
}

destruction_approved(rc) if {
	some item in data.exceptions
	item.control == "foundation.destructiveChange"
	rc.address in object.get(item, "addresses", [])
	plan.in_force(item)
}

invalid(id, text) := {"msg": sprintf("[%s] %s", [id, text]), "id": id, "address": ""}
