module "backup" {
  source = "../.."

  cluster_id         = "projects/customer-a-gkep-x1/locations/asia-south1/clusters/prod"
  project_id         = "customer-a-bkup-x1"
  name               = "prod"
  location           = "asia-south2"
  key_id             = "projects/customer-a-kms-x1/locations/asia-south2/keyRings/foundation/cryptoKeys/backup"
  target_rpo_minutes = 1440
  retention_days     = 30
  delete_lock_days   = 7
  labels             = { owner = "platform-team" }
}
