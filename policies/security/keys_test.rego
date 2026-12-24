package foundation.keys_test

import data.foundation.keys
import data.lib.testing as t

ids(rc) := result if {
	result := t.ids(keys.deny) with input as t.plan([rc])
}

key(rotation, destruction) := t.rc("google_kms_crypto_key", {"rotation_period": rotation, "destroy_scheduled_duration": destruction})

test_good_key if ids(key("7776000s", "2592000s")) == set()

test_slow_or_no_rotation if {
	ids(key("7776001s", "2592000s")) == {"KEY-ROTATION"}
	ids(key(null, "2592000s")) == {"KEY-ROTATION"}
}

test_quick_destruction if ids(key("7776000s", "86400s")) == {"KEY-DESTRUCTION"}

test_unknown if {
	rc := t.rc_unknown("google_kms_crypto_key", {}, {"rotation_period": true, "destroy_scheduled_duration": true})
	ids(rc) == {"KEY-ROTATION", "KEY-DESTRUCTION"}
}

access(key, region, role, member) := result if {
	rc := t.rc("google_kms_crypto_key_iam_member", {
		"crypto_key_id": sprintf("projects/customer-a-kms-x1/locations/%s/keyRings/foundation/cryptoKeys/%s", [region, key]),
		"role": role,
		"member": member,
	})
	result := t.ids(keys.deny) with input as t.plan([rc])
		with data.metadata as {"customer_id": "customer-a"}
		with data.spec as {"projects": {"id_suffix": "x1"}, "regions": {"primary": "asia-south1"}, "gke": {"enabled": true}, "backup": {"cross_region": true, "location": "asia-south2"}}
}

test_only_clusters_use_their_key if {
	role := "roles/cloudkms.cryptoKeyEncrypterDecrypter"
	google := "serviceAccount:service-1@container-engine-robot.iam.gserviceaccount.com"
	access("gke", "asia-south1", role, google) == set()
	access("data", "asia-south1", role, google) == {"KEY-ACCESS"}
	access("gke", "asia-south1", "roles/cloudkms.admin", google) == {"KEY-ACCESS"}
	access("gke", "asia-south1", role, "user:a@example.com") == {"KEY-ACCESS"}
	access("gke", "asia-south1", role, "serviceAccount:app@customer-a-shop-x1.iam.gserviceaccount.com") == {"KEY-ACCESS"}
}

test_backup_key if {
	role := "roles/cloudkms.cryptoKeyEncrypterDecrypter"
	volumes := "serviceAccount:service-1@gcp-sa-gkebackup.iam.gserviceaccount.com"
	clusters := "serviceAccount:service-1@container-engine-robot.iam.gserviceaccount.com"
	access("backup", "asia-south1", role, volumes) == set()
	access("backup", "asia-south1", role, clusters) == set()
	access("backup", "asia-south2", role, volumes) == set()
	access("backup", "us-central1", role, volumes) == {"KEY-ACCESS"}
	access("gke", "asia-south2", role, clusters) == {"KEY-ACCESS"}
	access("gke", "asia-south1", role, volumes) == {"KEY-ACCESS"}
	access("backup", "asia-south2", role, "user:a@example.com") == {"KEY-ACCESS"}
}

test_only_secret_manager_uses_the_data_key if {
	role := "roles/cloudkms.cryptoKeyEncrypterDecrypter"
	secrets := "serviceAccount:service-1@gcp-sa-secretmanager.iam.gserviceaccount.com"
	access("data", "asia-south1", role, secrets) == set()
	access("gke", "asia-south1", role, secrets) == {"KEY-ACCESS"}
	access("data", "asia-south2", role, secrets) == {"KEY-ACCESS"}
}
