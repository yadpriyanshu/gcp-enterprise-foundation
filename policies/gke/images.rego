# Clusters may start only images from the customer's own repositories, or from sources that
# customer.yaml lists. No exception is possible.
package foundation.gke_images

import data.lib.plan

policies := plan.of_type({"google_binary_authorization_policy"})

project_id(key) := sprintf("%s-%s-%s", [data.metadata.customer_id, key, data.spec.projects.id_suffix])

deny contains plan.result("GKE-IMAGES", rc, sprintf("%s %s, must be %v", [concat(".", [part | some part in path; is_string(part)]), plan.describe(rc, path), want])) if {
	some rc in policies
	some path, want in {
		["default_admission_rule", 0, "evaluation_mode"]: "ALWAYS_DENY",
		["default_admission_rule", 0, "enforcement_mode"]: "ENFORCED_BLOCK_AND_AUDIT_LOG",
	}
	not plan.known_equals(rc, path, want)
}

# These would replace the default rule for one cluster, namespace or service account.
deny contains plan.result("GKE-IMAGES", rc, "must not have rules for single clusters") if {
	some rc in policies
	not only_default_rule(rc)
}

only_default_rule(rc) if {
	not plan.unknown(rc, ["cluster_admission_rules"])
	count(object.get(rc.change.after, "cluster_admission_rules", [])) == 0
}

deny contains plan.result("GKE-IMAGES", rc, "allows images from a source that is not in customer.yaml") if {
	some rc in policies
	not known_sources_only(rc)
}

known_sources_only(rc) if {
	not plan.unknown(rc, ["admission_whitelist_patterns"])
	used := {pattern.name_pattern | some pattern in object.get(rc.change.after, "admission_whitelist_patterns", [])}
	count(used - allowed_sources) == 0
}

allowed_sources contains sprintf("%s-docker.pkg.dev/%s/%s/**", [data.spec.regions.primary, project_id("sec"), name]) if {
	some name, _ in data.spec.security.image_repositories
}

allowed_sources contains pattern if some pattern in data.spec.gke.allowed_images
