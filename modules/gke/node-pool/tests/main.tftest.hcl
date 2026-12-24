mock_provider "google" {}

variables {
  project_id      = "p"
  location        = "asia-south1"
  cluster_name    = "prod"
  name            = "general"
  machine_type    = "e2-standard-4"
  min_nodes       = 3
  max_nodes       = 9
  service_account = "gke-nodes@p.iam.gserviceaccount.com"
  labels          = { owner = "platform-team" }
}

run "secure_nodes" {
  assert {
    condition = alltrue([
      google_container_node_pool.this.node_config[0].shielded_instance_config[0].enable_secure_boot,
      google_container_node_pool.this.node_config[0].workload_metadata_config[0].mode == "GKE_METADATA",
      google_container_node_pool.this.network_config[0].enable_private_nodes,
      google_container_node_pool.this.management[0].auto_upgrade,
    ])
    error_message = "Every pool must be private, verified at boot and kept up to date."
  }

  assert {
    condition     = google_container_node_pool.this.autoscaling[0].total_max_node_count == 9
    error_message = "The limit must count the whole pool, not each zone."
  }
}

run "rejects_default_account_and_wrong_limits" {
  command = plan
  variables {
    service_account = "1-compute@developer.gserviceaccount.com"
    max_nodes       = 2
  }
  expect_failures = [var.service_account, var.max_nodes]
}

run "replacement_starts_beside_the_old_pool" {
  command = plan
  assert {
    condition     = google_container_node_pool.this.name_prefix == "general-"
    error_message = "A replacement pool needs a name of its own, or the old pool must go first."
  }
}

run "rejects_fractional_minimum" {
  command = plan
  variables {
    min_nodes = 1.5
  }
  expect_failures = [var.min_nodes]
}

run "rejects_tiny_disks" {
  command = plan
  variables {
    disk_size_gb = 10
  }
  expect_failures = [var.disk_size_gb]
}
