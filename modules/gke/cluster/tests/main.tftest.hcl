mock_provider "google" {}

variables {
  project_id           = "customer-a-gkep-x1"
  name                 = "prod"
  location             = "asia-south1"
  network_id           = "projects/customer-a-netp-x1/global/networks/prod"
  subnet_id            = "projects/customer-a-netp-x1/regions/asia-south1/subnetworks/gke"
  pods_range_name      = "pods"
  services_range_name  = "services"
  admin_ranges         = ["10.0.0.0/16"]
  secrets_key_id       = "projects/k/locations/asia-south1/keyRings/foundation/cryptoKeys/gke"
  node_service_account = "gke-nodes@customer-a-gkep-x1.iam.gserviceaccount.com"
  release_channel      = "REGULAR"
  maintenance_window   = { days = ["SA", "SU"], start_time = "20:00", hours = 6 }
  labels               = { owner = "platform-team" }
}

run "private_by_default" {
  assert {
    condition = alltrue([
      google_container_cluster.this.private_cluster_config[0].enable_private_nodes,
      google_container_cluster.this.private_cluster_config[0].enable_private_endpoint,
      !google_container_cluster.this.control_plane_endpoints_config[0].dns_endpoint_config[0].allow_external_traffic,
      length(google_container_cluster.this.master_authorized_networks_config[0].cidr_blocks) == 1,
    ])
    error_message = "Neither nodes nor the control plane may be reachable from the internet."
  }

  assert {
    condition     = google_container_cluster.this.maintenance_policy[0].recurring_window[0].end_time == "2026-01-02T02:00:00Z"
    error_message = "A window may cross midnight."
  }

  assert {
    condition     = output.workload_pool == "customer-a-gkep-x1.svc.id.goog"
    error_message = "Workloads must have their own identities."
  }
}

run "dns_access_has_no_address" {
  state_key = "dns"
  variables {
    admin_access = "dns"
  }
  assert {
    condition = alltrue([
      google_container_cluster.this.control_plane_endpoints_config[0].dns_endpoint_config[0].allow_external_traffic,
      !google_container_cluster.this.control_plane_endpoints_config[0].ip_endpoints_config[0].enabled,
      length(google_container_cluster.this.master_authorized_networks_config) == 0,
    ])
    error_message = "With DNS access there must be no IP address at all."
  }
}

run "rejects_a_zone" {
  command = plan
  variables {
    location = "asia-south1-a"
  }
  expect_failures = [var.location]
}

run "rejects_public_ranges_and_default_account" {
  command = plan
  variables {
    admin_ranges         = ["203.0.113.0/24"]
    node_service_account = "1-compute@developer.gserviceaccount.com"
  }
  expect_failures = [var.admin_ranges, var.node_service_account]
}

run "reports_posture_and_vulnerabilities" {
  command = plan
  assert {
    condition     = google_container_cluster.this.security_posture_config[0].mode == "BASIC" && google_container_cluster.this.security_posture_config[0].vulnerability_mode == "VULNERABILITY_BASIC"
    error_message = "Workload misconfigurations and vulnerable images must be reported."
  }
}

run "rejects_a_key_in_another_region" {
  command = plan
  variables {
    secrets_key_id = "projects/k/locations/us-central1/keyRings/foundation/cryptoKeys/gke"
  }
  expect_failures = [var.secrets_key_id]
}
