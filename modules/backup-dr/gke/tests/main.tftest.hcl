mock_provider "google" {}

variables {
  cluster_id             = "projects/c/locations/asia-south1/clusters/prod"
  project_id             = "b"
  project_number         = "222222"
  cluster_project_number = "111111"
  name                   = "prod"
  location               = "asia-south2"
  key_id                 = "projects/k/locations/asia-south2/keyRings/foundation/cryptoKeys/backup"
  target_rpo_minutes     = 60
  retention_days         = 15
  delete_lock_days       = 7
  labels                 = { owner = "platform-team" }
}

run "keeps_backups_away_from_the_cluster" {
  assert {
    condition = alltrue([
      google_gke_backup_backup_plan.this.project == "b",
      google_gke_backup_backup_plan.this.location == "asia-south2",
      google_gke_backup_backup_channel.this.project == "c",
      google_gke_backup_backup_channel.this.location == "asia-south1",
      google_gke_backup_backup_channel.this.destination_project == "projects/222222",
      google_gke_backup_restore_channel.this.project == "b",
      google_gke_backup_restore_channel.this.destination_project == "projects/111111",
    ])
    error_message = "The plan belongs in the backup project, and the channels must connect the two."
  }

  assert {
    condition = alltrue([
      google_gke_backup_backup_plan.this.backup_config[0].all_namespaces,
      google_gke_backup_backup_plan.this.backup_config[0].include_volume_data,
      google_gke_backup_backup_plan.this.backup_config[0].include_secrets,
      !google_gke_backup_backup_plan.this.backup_config[0].permissive_mode,
    ])
    error_message = "A backup must hold everything, or fail."
  }
}

run "rejects_unsafe_settings" {
  command = plan
  variables {
    project_id     = "c"
    key_id         = "projects/k/locations/asia-south1/keyRings/foundation/cryptoKeys/backup"
    retention_days = 16
  }
  expect_failures = [var.project_id, var.key_id, var.retention_days]
}

run "rejects_a_lock_longer_than_the_retention" {
  command = plan
  variables {
    delete_lock_days = 16
  }
  expect_failures = [var.delete_lock_days]
}

run "locks_retention_on_request" {
  command = plan
  variables {
    lock_retention = true
  }
  assert {
    condition     = google_gke_backup_backup_plan.this.retention_policy[0].locked
    error_message = "A locked plan must say so to Google."
  }
}

run "rejects_project_id_as_number" {
  command = plan
  variables {
    project_number = "customer-a-bkup-x1"
  }
  expect_failures = [var.project_number]
}
