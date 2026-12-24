mock_provider "google" {}

variables {
  customer = {
    metadata = { customer_id = "customer-a" }
    spec = {
      projects = { cost_center = "platform", owner = "platform-team" }
      regions  = { primary = "asia-south1" }
      gke      = { environments = ["prod", "nonprod"] }
      backup   = { profile = "BUSINESS", cross_region = true, location = "asia-south2", retention_days = 30, delete_lock_days = 7 }
    }
  }
  interfaces = {
    projects      = { project_ids = { bkup = "b" }, project_numbers = { bkup = "333333", gkep = "111111", gken = "222222" } }
    audit-kms     = { key_ids = { backup = "projects/k/locations/asia-south2/keyRings/foundation/cryptoKeys/backup" } }
    "gke/prod"    = { cluster_id = "projects/p/locations/asia-south1/clusters/prod" }
    "gke/nonprod" = { cluster_id = "projects/n/locations/asia-south1/clusters/nonprod" }
  }
}

run "one_plan_per_cluster" {
  assert {
    condition     = jsonencode(keys(output.backup_plan_ids)) == jsonencode(["nonprod", "prod"])
    error_message = "Every configured cluster needs a backup plan."
  }
}

run "business_backups_are_locked_and_restore_home" {
  command = plan
  assert {
    condition     = module.clusters["prod"].lock_retention && module.clusters["nonprod"].lock_retention
    error_message = "BUSINESS and CRITICAL backups must have locked retention."
  }
  assert {
    condition     = module.clusters["prod"].restore_destination == "projects/111111" && module.clusters["nonprod"].restore_destination == "projects/222222"
    error_message = "Each cluster's backups may be restored only to its own project."
  }
}
