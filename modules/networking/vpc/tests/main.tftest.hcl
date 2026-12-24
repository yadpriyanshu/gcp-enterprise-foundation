mock_provider "google" {}

variables {
  project_id        = "customer-a-netp-x1"
  name              = "prod"
  description       = "Production network."
  flow_log_sampling = 0.5
  google_api_ranges = ["199.36.153.8/30"]
  internet_route    = false
  subnets = {
    app = { region = "asia-south1", range = "10.0.0.0/20" }
    gke = { region = "asia-south1", range = "10.0.16.0/20", secondary_ranges = { pods = "10.0.128.0/17", services = "10.0.32.0/20" } }
  }
}

run "private_by_default" {
  assert {
    condition     = google_compute_network.this.auto_create_subnetworks == false && google_compute_network.this.delete_default_routes_on_create
    error_message = "The network must start with no subnets and no way out."
  }

  assert {
    condition     = length(google_compute_route.internet) == 0 && length(google_compute_route.google_apis) == 1
    error_message = "Only Google APIs may be reachable without an internet route."
  }

  assert {
    condition     = alltrue([for subnet in google_compute_subnetwork.this : subnet.private_ip_google_access && length(subnet.log_config) == 1])
    error_message = "Every subnet needs private access and flow logs."
  }

  assert {
    condition     = jsonencode(output.subnets["gke"].secondary_ranges) == jsonencode(["pods", "services"])
    error_message = "Later roots need the names of the secondary ranges."
  }
}

run "internet_route_on_request" {
  command = plan
  variables {
    internet_route = true
  }
  assert {
    condition     = google_compute_route.internet[0].dest_range == "0.0.0.0/0"
    error_message = "NAT needs a default route."
  }
}

run "flow_logs_cannot_be_off" {
  command = plan
  variables {
    flow_log_sampling = 0
  }
  expect_failures = [var.flow_log_sampling]
}
