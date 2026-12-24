package foundation.backup_test

import data.foundation.backup
import data.lib.testing as t

ids(rc) := with_settings(rc, {"profile": "STANDARD", "cross_region": true, "location": "asia-south2", "retention_days": 30})

with_settings(rc, settings) := result if {
	result := t.ids(backup.deny) with input as t.plan([rc])
		with data.metadata as {"customer_id": "customer-a"}
		with data.spec as {
			"projects": {"id_suffix": "x1"},
			"regions": {"primary": "asia-south1"},
			"gke": {"location": "asia-south1", "environments": ["prod"]},
			"backup": settings,
		}
}

good := {
	"project": "customer-a-bkup-x1",
	"location": "asia-south2",
	"name": "prod",
	"cluster": "projects/customer-a-gkep-x1/locations/asia-south1/clusters/prod",
	"deactivated": false,
	"backup_schedule": [{"paused": false, "rpo_config": [{"target_rpo_minutes": 1440}]}],
	"retention_policy": [{"backup_retain_days": 30, "backup_delete_lock_days": 7}],
	"backup_config": [{
		"all_namespaces": true,
		"include_volume_data": true,
		"include_secrets": true,
		"permissive_mode": false,
		"encryption_key": [{"gcp_kms_encryption_key": "projects/customer-a-kms-x1/locations/asia-south2/keyRings/foundation/cryptoKeys/backup"}],
	}],
}

backup_plan(change) := t.rc("google_gke_backup_backup_plan", object.union(good, change))

config(change) := {"backup_config": [object.union(good.backup_config[0], change)]}

test_configured_plan if ids(backup_plan({})) == set()

test_weaker_plans if {
	every change in [
		{"project": "customer-a-gkep-x1"},
		{"location": "asia-south1"},
		{"deactivated": true},
		{"cluster": "projects/customer-a-gken-x1/locations/asia-south1/clusters/nonprod"},
		{"backup_schedule": [{"paused": true, "rpo_config": [{"target_rpo_minutes": 1440}]}]},
		{"backup_schedule": [{"paused": false, "rpo_config": [{"target_rpo_minutes": 2880}]}]},
		{"backup_schedule": []},
		{"retention_policy": [{"backup_retain_days": 7, "backup_delete_lock_days": 7}]},
		{"retention_policy": [{"backup_retain_days": 30, "backup_delete_lock_days": 0}]},
		config({"all_namespaces": null}),
		config({"include_volume_data": false}),
		config({"include_secrets": false}),
		config({"permissive_mode": true}),
		config({"encryption_key": []}),
	] {
		ids(backup_plan(change)) == {"BACKUP"}
	}
}

test_same_region if {
	settings := {"profile": "STANDARD", "retention_days": 30}
	with_settings(backup_plan({}), settings) == {"BACKUP"}
	home := object.union({"location": "asia-south1"}, config({"encryption_key": [{"gcp_kms_encryption_key": "projects/customer-a-kms-x1/locations/asia-south1/keyRings/foundation/cryptoKeys/backup"}]}))
	with_settings(backup_plan(home), settings) == set()
}

test_unknown_cluster if {
	rc := t.rc_unknown("google_gke_backup_backup_plan", object.remove(good, ["cluster"]), {"cluster": true})
	ids(rc) == {"BACKUP"}
}

to_backup(destination) := t.rc("google_gke_backup_backup_channel", object.union({"project": "customer-a-gkep-x1", "name": "foundation"}, destination))

to_cluster(destination) := t.rc("google_gke_backup_restore_channel", object.union({"project": "customer-a-bkup-x1", "name": "prod"}, destination))

test_channels if {
	ids(to_backup({"destination_project": "projects/customer-a-bkup-x1"})) == set()
	ids(to_backup({"destination_project": "projects/12", "destination_project_id": "customer-a-bkup-x1"})) == set()
	ids(to_backup({"destination_project": "projects/12"})) == {"BACKUP"}
	ids(to_backup({"destination_project": "projects/other", "destination_project_id": "customer-a-bkup-x1"})) == {"BACKUP"}
	ids(to_cluster({"destination_project": "projects/customer-a-gkep-x1"})) == set()
	ids(to_cluster({"destination_project": "projects/customer-a-gken-x1"})) == {"BACKUP"}
	ids(to_cluster({"destination_project": "projects/customer-b-gkep-x1"})) == {"BACKUP"}
}

numbered(rc) := result if {
	result := t.ids(backup.deny) with input as object.union(t.plan([rc]), {"variables": {"interfaces": {"value": {"projects": {"project_numbers": {"bkup": "13", "gkep": "11"}}}}}})
		with data.metadata as {"customer_id": "customer-a"}
		with data.spec as {
			"projects": {"id_suffix": "x1"},
			"regions": {"primary": "asia-south1"},
			"gke": {"location": "asia-south1", "environments": ["prod"]},
			"backup": {"profile": "STANDARD", "retention_days": 30},
		}
}

test_channels_by_project_number if {
	numbered(to_backup({"destination_project": "projects/13"})) == set()
	numbered(to_backup({"destination_project": "projects/11"})) == {"BACKUP"}
	numbered(to_cluster({"destination_project": "projects/11"})) == set()
	numbered(to_cluster({"destination_project": "projects/13"})) == {"BACKUP"}
	numbered(to_cluster({"destination_project": "projects/99"})) == {"BACKUP"}
}

test_business_profiles_lock_retention if {
	settings := {"profile": "BUSINESS", "cross_region": true, "location": "asia-south2", "retention_days": 30}
	rpo := {"backup_schedule": [{"paused": false, "rpo_config": [{"target_rpo_minutes": 240}]}]}
	with_settings(backup_plan(rpo), settings) == {"BACKUP"}
	locked := object.union(rpo, {"retention_policy": [{"backup_retain_days": 30, "backup_delete_lock_days": 7, "locked": true}]})
	with_settings(backup_plan(locked), settings) == set()
}
