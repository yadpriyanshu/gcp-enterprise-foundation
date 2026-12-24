mock_provider "google" {}

variables {
  project_id = "customer-a-netp-x1"
  network_id = "projects/customer-a-netp-x1/global/networks/prod"
  regions    = ["asia-south1", "asia-south2"]
}

run "one_gateway_per_region" {
  assert {
    condition     = jsonencode(output.regions) == jsonencode(["asia-south1", "asia-south2"])
    error_message = "Every region needs its own gateway."
  }

  assert {
    condition     = alltrue([for nat in google_compute_router_nat.this : nat.log_config[0].enable])
    error_message = "Dropped connections must be logged."
  }
}
