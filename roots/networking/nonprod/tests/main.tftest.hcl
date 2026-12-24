mock_provider "google" {}

variables {
  customer = {
    metadata = { customer_id = "customer-a" }
    spec = {
      gke      = { enabled = false, environments = [] }
      regions  = { primary = "asia-south1" }
      projects = { cost_center = "platform", owner = "platform-team", additional = {} }
      network = {
        connected_external_cidrs = []
        flow_log_sampling        = 0.5
        nat_enabled              = false
        environments = { for name in ["prod", "nonprod"] : name => {
          cidrs = ["10.0.0.0/16"], firewall_rules = {}, subnets = { (name) = { region = null, range = "10.0.0.0/20", secondary_ranges = {} } }
        } }
      }
    }
  }
  interfaces = { projects = {
    project_ids     = { netp = "customer-a-netp-x1", netn = "customer-a-netn-x1" }
    project_numbers = { netp = "1", netn = "2" }
  } }
}

run "builds_only_its_own_environment" {
  assert {
    condition     = jsonencode(keys(output.subnets)) == jsonencode(["nonprod"])
    error_message = "This root must build the nonprod network."
  }
}
