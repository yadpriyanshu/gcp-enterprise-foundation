mock_provider "google" {}

variables {
  environment = "prod"
  customer = {
    metadata = { customer_id = "customer-a" }
    spec = {
      gke     = { enabled = true, environments = ["prod"] }
      regions = { primary = "asia-south1" }
      projects = { cost_center = "platform", owner = "platform-team", additional = {
        shop    = { environment = "prod", subnets = ["app"] }
        shopdev = { environment = "nonprod", subnets = ["app"] }
        alone   = { environment = "prod", subnets = [] }
      } }
      network = {
        connected_external_cidrs = ["192.168.0.0/16"]
        flow_log_sampling        = 0.5
        nat_enabled              = true
        environments = {
          prod = { cidrs = ["10.0.0.0/16"], firewall_rules = {}, subnets = {
            app  = { region = null, range = "10.0.0.0/20", secondary_ranges = {} }
            gke  = { region = null, range = "10.0.32.0/20", secondary_ranges = {} }
            copy = { region = "asia-south2", range = "10.0.16.0/20", secondary_ranges = {} }
          } }
          nonprod = { cidrs = ["10.1.0.0/16"], firewall_rules = {}, subnets = {
            app = { region = null, range = "10.1.0.0/20", secondary_ranges = {} }
          } }
        }
      }
    }
  }
  interfaces = { projects = {
    project_ids     = { netp = "customer-a-netp-x1", netn = "customer-a-netn-x1", shop = "customer-a-shop-x1", shopdev = "customer-a-shopdev-x1", alone = "customer-a-alone-x1", gkep = "customer-a-gkep-x1" }
    project_numbers = { netp = "1", netn = "2", shop = "3", shopdev = "4", alone = "5", gkep = "6" }
  } }
}

run "production" {
  assert {
    condition     = output.host_project_id == "customer-a-netp-x1" && jsonencode(keys(output.service_projects)) == jsonencode(["gkep", "shop"])
    error_message = "Only the cluster and production projects with a subnet may join the production network."
  }

  assert {
    condition     = output.subnets["app"].region == "asia-south1" && output.subnets["copy"].region == "asia-south2"
    error_message = "A subnet must default to the primary region."
  }

  assert {
    condition     = length(module.nat.regions) == 2
    error_message = "Every region with a subnet needs NAT."
  }

  assert {
    condition     = jsonencode(module.firewall.cluster_ranges) == jsonencode(["10.0.32.0/20"])
    error_message = "The policy runs before classic rules, so the cluster's own traffic must be allowed in it."
  }
}

run "nonproduction" {
  state_key = "nonproduction"
  variables {
    environment = "nonprod"
  }
  assert {
    condition     = output.host_project_id == "customer-a-netn-x1" && jsonencode(keys(output.service_projects)) == jsonencode(["shopdev"])
    error_message = "Only non-production projects with a subnet may join the non-production network."
  }

  assert {
    condition     = length(module.firewall.cluster_ranges) == 0
    error_message = "A network without a cluster needs no cluster rules."
  }
}
