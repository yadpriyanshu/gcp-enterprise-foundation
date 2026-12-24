package foundation.storage

import data.lib.plan

buckets := plan.of_type({"google_storage_bucket"})

deny contains plan.result("STORAGE-PUBLIC", rc, sprintf("public_access_prevention %s, must be \"enforced\"", [plan.describe(rc, path)])) if {
	path := ["public_access_prevention"]
	some rc in buckets
	not plan.known_equals(rc, path, "enforced")
	not plan.excepted("storage.publicAccessPrevention", rc)
}

deny contains plan.result("STORAGE-ACL", rc, sprintf("uniform_bucket_level_access %s, must be true", [plan.describe(rc, path)])) if {
	path := ["uniform_bucket_level_access"]
	some rc in buckets
	not plan.known_equals(rc, path, true)
}

deny contains plan.result("STORAGE-ACL", rc, "bucket and object ACLs are prohibited") if {
	some rc in plan.resources
	regex.match(`^google_storage_.*(_acl|_access_control)$`, rc.type)
}
