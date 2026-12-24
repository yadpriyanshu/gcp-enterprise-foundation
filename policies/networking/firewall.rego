package foundation.networking

import data.lib.plan

# Wide enough that no legitimate internal source needs it. Checking the prefix length
# also catches 0.0.0.0/1 plus 128.0.0.0/1.
broad(cidr) if to_number(split(cidr, "/")[1]) < 8

# Each kind of rule: where its action, direction and sources live.
vpc_rules := plan.of_type({"google_compute_firewall"})

policy_rules := plan.of_type({
	"google_compute_firewall_policy_rule",
	"google_compute_network_firewall_policy_rule",
	"google_compute_region_network_firewall_policy_rule",
})

sources(rc) := ["source_ranges"] if rc in vpc_rules

sources(rc) := ["match", 0, "src_ip_ranges"] if rc in policy_rules

allows_ingress(rc) if {
	rc in vpc_rules
	not plan.known_equals(rc, ["direction"], "EGRESS")
	not blocks_only(rc)
}

allows_ingress(rc) if {
	rc in policy_rules
	not plan.known_equals(rc, ["direction"], "EGRESS")
	not plan.known_equals(rc, ["action"], "deny")
}

blocks_only(rc) if {
	not plan.unknown(rc, ["allow"])
	count(object.get(rc.change.after, "allow", [])) == 0
}

deny contains plan.result("NET-OPEN-INGRESS", rc, sprintf("allows ingress from %s", [cidr])) if {
	some rc in vpc_rules | policy_rules
	allows_ingress(rc)
	some cidr in plan.value(rc, sources(rc))
	broad(cidr)
}

deny contains plan.result("NET-OPEN-INGRESS", rc, "ingress sources are unknown until apply") if {
	some rc in vpc_rules | policy_rules
	allows_ingress(rc)
	source_unknown(rc)
}

source_unknown(rc) if plan.unknown(rc, sources(rc))

source_unknown(rc) if {
	some unknown in object.get(rc.change.after_unknown, sources(rc), [])
	unknown == true
}

# With no source at all, GCP allows every address.
deny contains plan.result("NET-OPEN-INGRESS", rc, "has no source restriction") if {
	some rc in vpc_rules
	allows_ingress(rc)
	not source_unknown(rc)
	every key in ["source_ranges", "source_tags", "source_service_accounts"] {
		empty(plan.value(rc, [key]))
	}
}

deny contains plan.result("NET-OPEN-INGRESS", rc, "has no source range") if {
	some rc in policy_rules
	allows_ingress(rc)
	not source_unknown(rc)
	empty(plan.value(rc, sources(rc)))
}

empty(null)

empty(list) if count(list) == 0

deny contains plan.result("NET-DEFAULT", rc, sprintf("auto_create_subnetworks %s, must be false", [plan.describe(rc, path)])) if {
	path := ["auto_create_subnetworks"]
	some rc in plan.of_type({"google_compute_network"})
	not plan.known_equals(rc, path, false)
}
