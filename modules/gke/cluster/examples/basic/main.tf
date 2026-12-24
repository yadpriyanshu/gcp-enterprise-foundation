module "cluster" {
  source = "../.."

  project_id           = "customer-a-gkep-x1"
  name                 = "prod"
  location             = "asia-south1"
  network_id           = "projects/customer-a-netp-x1/global/networks/prod"
  subnet_id            = "projects/customer-a-netp-x1/regions/asia-south1/subnetworks/gke"
  pods_range_name      = "pods"
  services_range_name  = "services"
  admin_ranges         = ["10.0.0.0/16"]
  secrets_key_id       = "projects/customer-a-kms-x1/locations/asia-south1/keyRings/foundation/cryptoKeys/gke"
  node_service_account = "gke-nodes@customer-a-gkep-x1.iam.gserviceaccount.com"
  release_channel      = "REGULAR"
  maintenance_window   = { days = ["SA", "SU"], start_time = "20:00", hours = 6 }
  labels               = { owner = "platform-team" }
}
