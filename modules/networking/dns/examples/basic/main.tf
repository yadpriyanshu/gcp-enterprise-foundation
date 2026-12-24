module "dns" {
  source = "../.."

  project_id           = "customer-a-netp-x1"
  name                 = "prod"
  network_id           = "projects/customer-a-netp-x1/global/networks/prod"
  google_api_domains   = { "googleapis.com" = "private.googleapis.com" }
  google_api_addresses = ["199.36.153.8", "199.36.153.9", "199.36.153.10", "199.36.153.11"]
  labels               = { owner = "platform-team" }
}
