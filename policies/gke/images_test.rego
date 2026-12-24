package foundation.gke_images_test

import data.foundation.gke_images
import data.lib.testing as t

ids(rc) := result if {
	result := t.ids(gke_images.deny) with input as t.plan([rc])
		with data.metadata as {"customer_id": "customer-a"}
		with data.spec as {
			"projects": {"id_suffix": "x1"},
			"regions": {"primary": "asia-south1"},
			"security": {"image_repositories": {"apps": {}}},
			"gke": {"allowed_images": ["registry.example.com/base/*"]},
		}
}

policy(change) := t.rc("google_binary_authorization_policy", object.union(
	{
		"default_admission_rule": [{"evaluation_mode": "ALWAYS_DENY", "enforcement_mode": "ENFORCED_BLOCK_AND_AUDIT_LOG"}],
		"admission_whitelist_patterns": [{"name_pattern": "asia-south1-docker.pkg.dev/customer-a-sec-x1/apps/**"}],
		"cluster_admission_rules": [],
	},
	change,
))

test_own_and_listed_sources if {
	ids(policy({})) == set()
	ids(policy({"admission_whitelist_patterns": [{"name_pattern": "registry.example.com/base/*"}]})) == set()
}

test_other_sources if {
	every pattern in ["**", "docker.io/library/*", "asia-south1-docker.pkg.dev/customer-b-sec-x1/apps/**", "asia-south1-docker.pkg.dev/customer-a-sec-x1/other/**"] {
		ids(policy({"admission_whitelist_patterns": [{"name_pattern": pattern}]})) == {"GKE-IMAGES"}
	}
}

test_weaker_rules if {
	ids(policy({"default_admission_rule": [{"evaluation_mode": "ALWAYS_ALLOW", "enforcement_mode": "ENFORCED_BLOCK_AND_AUDIT_LOG"}]})) == {"GKE-IMAGES"}
	ids(policy({"default_admission_rule": [{"evaluation_mode": "ALWAYS_DENY", "enforcement_mode": "DRYRUN_AUDIT_LOG_ONLY"}]})) == {"GKE-IMAGES"}
	ids(policy({"cluster_admission_rules": [{"cluster": "asia-south1.prod"}]})) == {"GKE-IMAGES"}
}
