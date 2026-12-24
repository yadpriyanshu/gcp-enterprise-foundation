module "pool" {
  source = "../.."

  project_id      = "customer-a-gkep-x1"
  location        = "asia-south1"
  cluster_name    = "prod"
  name            = "general"
  machine_type    = "e2-standard-4"
  min_nodes       = 3
  max_nodes       = 9
  service_account = "gke-nodes@customer-a-gkep-x1.iam.gserviceaccount.com"
  labels          = { owner = "platform-team" }
}
