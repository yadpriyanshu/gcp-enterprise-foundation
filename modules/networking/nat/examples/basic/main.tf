module "nat" {
  source = "../.."

  project_id = "customer-a-netp-x1"
  network_id = "projects/customer-a-netp-x1/global/networks/prod"
  regions    = ["asia-south1"]
}
