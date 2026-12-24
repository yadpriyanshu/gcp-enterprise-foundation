# Builders used only by policy tests.
package lib.testing

plan(resource_changes) := {
	"format_version": "1.2",
	"complete": true,
	"errored": false,
	"resource_changes": resource_changes,
}

rc(type, after) := rc_unknown(type, after, {})

# The address is inside nested modules on purpose.
rc_unknown(type, after, after_unknown) := {
	"address": sprintf("module.outer.module.inner[\"k\"].%s.this", [type]),
	"mode": "managed",
	"type": type,
	"change": {"actions": ["create"], "after": after, "after_unknown": after_unknown},
}

with_actions(change, actions) := object.union(change, {"change": {"actions": actions}})

deleted(type) := {
	"address": sprintf("module.outer.%s.this", [type]),
	"mode": "managed",
	"type": type,
	"change": {"actions": ["delete"], "after": null, "after_unknown": {}},
}

exception(control, expires_on) := [{
	"id": "EXC-0001",
	"control": control,
	"scope": "projects/example-project",
	"approved_on": "2027-01-10",
	"expires_on": expires_on,
}]

now := time.parse_ns("2006-01-02", "2027-02-01")

ids(results) := {r.id | some r in results}
