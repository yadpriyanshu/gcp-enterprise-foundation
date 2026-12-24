# Helpers for reading Terraform plan JSON. An unknown value is never treated as compliant.
package lib.plan

# Every managed resource that will exist after the apply, including unchanged ones.
resources contains rc if {
	some rc in input.resource_changes
	rc.mode == "managed"
	is_object(rc.change.after)
}

of_type(types) := {rc | some rc in resources; rc.type in types}

value(rc, path) := object.get(rc.change.after, path, null)

# True when the attribute, or any block containing it, is only known after apply.
unknown(rc, path) if {
	some n in numbers.range(1, count(path))
	object.get(object.get(rc.change, "after_unknown", {}), array.slice(path, 0, n), false) == true
}

known_equals(rc, path, want) if {
	not unknown(rc, path)
	value(rc, path) == want
}

describe(rc, path) := "is unknown until apply" if unknown(rc, path)

describe(rc, path) := sprintf("is %v", [json.marshal(value(rc, path))]) if not unknown(rc, path)

result(id, rc, text) := {
	"msg": sprintf("[%s] %s: %s", [id, rc.address, text]),
	"id": id,
	"address": rc.address,
}

# A narrow exception that is approved and has not expired. Only rules that call this
# can be excepted. The file itself is validated earlier by foundationctl.
excepted(control, rc) if {
	some item in data.exceptions
	item.control == control
	not unknown(rc, ["project"])
	item.scope == sprintf("projects/%s", [value(rc, ["project"])])
	in_force(item)
}

in_force(item) if {
	now := time.now_ns()
	time.parse_ns("2006-01-02", item.approved_on) <= now
	now < time.parse_ns("2006-01-02", item.expires_on)
}
