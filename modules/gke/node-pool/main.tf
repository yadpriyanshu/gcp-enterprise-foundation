resource "google_container_node_pool" "this" {
  project  = var.project_id
  location = var.location
  cluster  = var.cluster_name
  # A new pool gets a new name, so it can start before the old one is removed.
  name_prefix = "${var.name}-"

  # Counts are for the whole pool. The region's zones share them as evenly as they can.
  initial_node_count = 1
  autoscaling {
    total_min_node_count = var.min_nodes
    total_max_node_count = var.max_nodes
    location_policy      = "BALANCED"
  }

  management {
    auto_repair  = true
    auto_upgrade = true
  }
  upgrade_settings {
    strategy        = "SURGE"
    max_surge       = 1
    max_unavailable = 0
  }

  # A pool could otherwise override the cluster's setting.
  network_config {
    enable_private_nodes = true
  }

  node_config {
    machine_type    = var.machine_type
    image_type      = "COS_CONTAINERD"
    disk_type       = "pd-balanced"
    disk_size_gb    = var.disk_size_gb
    service_account = var.service_account
    # What nodes may do is limited by the roles of their account.
    oauth_scopes = ["https://www.googleapis.com/auth/cloud-platform"]
    metadata     = { disable-legacy-endpoints = "true" }

    shielded_instance_config {
      enable_secure_boot          = true
      enable_integrity_monitoring = true
    }
    workload_metadata_config {
      mode = "GKE_METADATA"
    }
    kubelet_config {
      insecure_kubelet_readonly_port_enabled = "FALSE"
    }

    resource_labels = var.labels
  }

  timeouts {
    create = "60m"
    update = "120m"
  }

  # The autoscaler decides after the first nodes exist. A change that replaces the pool
  # creates the new one first, so the cluster is never left without nodes.
  lifecycle {
    create_before_destroy = true
    ignore_changes        = [initial_node_count]
  }
}
