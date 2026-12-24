module "vpc" {
  source = "../.."

  project_id        = "customer-a-netp-x1"
  name              = "prod"
  description       = "Production network."
  flow_log_sampling = 0.5
  google_api_ranges = ["199.36.153.8/30"]
  internet_route    = false
  subnets = {
    app = { region = "asia-south1", range = "10.0.0.0/20" }
  }
}
