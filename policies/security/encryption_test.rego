package foundation.security_test

import data.foundation.security
import data.lib.testing as t

ids(rc) := result if {
	result := t.ids(security.deny) with input as t.plan([rc])
}

bucket(class, encryption) := t.rc("google_storage_bucket", {
	"labels": {"data_classification": class},
	"encryption": encryption,
})

key := [{"default_kms_key_name": "projects/p/locations/l/keyRings/r/cryptoKeys/k"}]

test_encryption if {
	ids(bucket("restricted", key)) == set()
	ids(bucket("restricted", [])) == {"CMEK"}
	ids(bucket("confidential", [{"default_kms_key_name": ""}])) == {"CMEK"}
	ids(bucket("internal", [])) == set()
	ids(t.rc("google_storage_bucket", {})) == set()
}

test_unknown if {
	after := {"labels": {"data_classification": "restricted"}, "encryption": [{}]}
	ids(t.rc_unknown("google_storage_bucket", after, {"encryption": [{"default_kms_key_name": true}]})) == {"CMEK"}
	ids(t.rc_unknown("google_storage_bucket", {}, {"labels": true})) == {"CMEK"}
}
