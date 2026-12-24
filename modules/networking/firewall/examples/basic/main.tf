module "firewall" {
  source = "../.."

  project_id        = "customer-a-netp-x1"
  name              = "prod"
  network_id        = "projects/customer-a-netp-x1/global/networks/prod"
  internal_ranges   = ["10.0.0.0/16"]
  google_api_ranges = ["199.36.153.8/30"]
  internet_https    = true
  rules = {
    office-to-app = {
      description = "Office network to the web application."
      direction   = "ingress"
      priority    = 1000
      from        = ["192.168.10.0/24"]
      to          = ["10.0.0.0/20"]
      protocol    = "tcp"
      ports       = ["443"]
    }
  }
}
