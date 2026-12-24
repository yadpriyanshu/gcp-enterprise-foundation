package foundation.storage_test

import data.foundation.storage
import data.lib.testing as t

ids(rc) := result if {
	result := t.ids(storage.deny) with input as t.plan([rc])
}

good := {
	"project": "example-project",
	"public_access_prevention": "enforced",
	"uniform_bucket_level_access": true,
}

bucket(change) := t.rc("google_storage_bucket", object.union(good, change))

test_compliant if ids(bucket({})) == set()

# SEC-01, offline half.
test_public if {
	every setting in ["inherited", null] {
		ids(bucket({"public_access_prevention": setting})) == {"STORAGE-PUBLIC"}
	}
}

test_unknown if {
	rc := t.rc_unknown("google_storage_bucket", good, {"public_access_prevention": true, "uniform_bucket_level_access": true})
	ids(rc) == {"STORAGE-PUBLIC", "STORAGE-ACL"}
}

test_acl if {
	ids(bucket({"uniform_bucket_level_access": false})) == {"STORAGE-ACL"}
	ids(t.rc("google_storage_bucket_acl", {})) == {"STORAGE-ACL"}
	ids(t.rc("google_storage_object_access_control", {})) == {"STORAGE-ACL"}
}

with_exception(control, expires, change) := result if {
	result := t.ids(storage.deny) with input as t.plan([bucket(change)])
		with data.exceptions as t.exception(control, expires)
		with time.now_ns as t.now
}

public := {"public_access_prevention": "inherited"}

test_exception if {
	control := "storage.publicAccessPrevention"
	with_exception(control, "2027-04-10", public) == set()
	with_exception(control, "2027-01-31", public) == {"STORAGE-PUBLIC"}
	with_exception("compute.requireOsLogin", "2027-04-10", public) == {"STORAGE-PUBLIC"}
	with_exception(control, "2027-04-10", object.union(public, {"project": "other"})) == {"STORAGE-PUBLIC"}
}
