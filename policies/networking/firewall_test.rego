package foundation.networking_test

import data.foundation.networking
import data.lib.testing as t

ids(rc) := result if {
	result := t.ids(networking.deny) with input as t.plan([rc])
}

rule(change) := t.rc("google_compute_firewall", object.union(
	{"direction": "INGRESS", "allow": [{"protocol": "tcp", "ports": ["22"]}], "source_ranges": ["10.0.0.0/16"]},
	change,
))

test_internal if ids(rule({})) == set()

test_open if {
	every cidr in ["0.0.0.0/0", "0.0.0.0/1", "::/0"] {
		ids(rule({"source_ranges": ["10.0.0.0/16", cidr]})) == {"NET-OPEN-INGRESS"}
	}
}

test_direction_defaults_to_ingress if {
	ids(rule({"direction": null, "source_ranges": ["0.0.0.0/0"]})) == {"NET-OPEN-INGRESS"}
}

test_egress_and_deny if {
	ids(rule({"direction": "EGRESS", "source_ranges": null})) == set()
	ids(rule({"allow": [], "deny": [{"protocol": "all"}], "source_ranges": ["0.0.0.0/0"]})) == set()
}

test_no_source if ids(rule({"source_ranges": null})) == {"NET-OPEN-INGRESS"}

test_tag_source if ids(rule({"source_ranges": null, "source_tags": ["web"]})) == set()

test_unknown_source if {
	after := {"direction": "INGRESS", "allow": [{"protocol": "tcp"}]}
	ids(t.rc_unknown("google_compute_firewall", after, {"source_ranges": true})) == {"NET-OPEN-INGRESS"}
	listed := object.union(after, {"source_ranges": [null]})
	ids(t.rc_unknown("google_compute_firewall", listed, {"source_ranges": [true]})) == {"NET-OPEN-INGRESS"}
}

policy_rule(action, cidrs) := t.rc("google_compute_network_firewall_policy_rule", {
	"direction": "INGRESS",
	"action": action,
	"match": [{"src_ip_ranges": cidrs}],
})

test_policy_rule if {
	ids(policy_rule("allow", ["0.0.0.0/0"])) == {"NET-OPEN-INGRESS"}
	ids(policy_rule("goto_next", ["0.0.0.0/0"])) == {"NET-OPEN-INGRESS"}
	ids(policy_rule("deny", ["0.0.0.0/0"])) == set()
	ids(policy_rule("allow", ["10.0.0.0/16"])) == set()
}

test_policy_rule_unknown_match if {
	rc := t.rc_unknown("google_compute_firewall_policy_rule", {"direction": "INGRESS", "action": "allow"}, {"match": true})
	ids(rc) == {"NET-OPEN-INGRESS"}
}

test_auto_subnets if {
	ids(t.rc("google_compute_network", {"auto_create_subnetworks": false})) == set()
	ids(t.rc("google_compute_network", {"auto_create_subnetworks": true})) == {"NET-DEFAULT"}
	ids(t.rc("google_compute_network", {})) == {"NET-DEFAULT"}
}

test_policy_rule_without_source if {
	rule := {"direction": "INGRESS", "action": "allow", "match": [{"src_ip_ranges": null, "dest_ip_ranges": ["10.0.0.0/8"]}]}
	t.ids(networking.deny) == {"NET-OPEN-INGRESS"} with input as t.plan([t.rc("google_compute_network_firewall_policy_rule", rule)])
}
