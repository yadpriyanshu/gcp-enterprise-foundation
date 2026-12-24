# A regional cluster without public addresses. The security settings are fixed here on
# purpose: customers choose the size, the channel and the maintenance window, not these.
#trivy:ignore:GCP-0061 Set whenever the control plane has an address. With DNS access it has none.
resource "google_container_cluster" "this" {
  #checkov:skip=CKV_GCP_12:The chosen datapath always enforces network policies. This check looks for the older setting.
  #checkov:skip=CKV_GCP_65:Kubernetes groups need a fixed group name in the customer's directory. Access uses IAM instead.
  #checkov:skip=CKV_GCP_66:Set through evaluation_mode, which replaced the setting this check looks for.
  #checkov:skip=CKV_GCP_69:The first pool is removed at once. Every other pool sets this, and the policy check enforces it.
  project     = var.project_id
  name        = var.name
  location    = var.location
  description = "Managed by Terraform."

  network         = var.network_id
  subnetwork      = var.subnet_id
  networking_mode = "VPC_NATIVE"
  ip_allocation_policy {
    cluster_secondary_range_name  = var.pods_range_name
    services_secondary_range_name = var.services_range_name
  }

  # Includes enforcement of Kubernetes network policies.
  datapath_provider           = "ADVANCED_DATAPATH"
  enable_intranode_visibility = true

  private_cluster_config {
    enable_private_nodes    = true
    enable_private_endpoint = true
  }

  # Either a private address, or Google's DNS name, which IAM guards. Never a public address.
  control_plane_endpoints_config {
    dns_endpoint_config {
      allow_external_traffic    = var.admin_access == "dns"
      enable_k8s_tokens_via_dns = false
      enable_k8s_certs_via_dns  = false
    }
    ip_endpoints_config {
      enabled = var.admin_access == "private"
    }
  }

  dynamic "master_authorized_networks_config" {
    for_each = var.admin_access == "private" ? [true] : []
    content {
      gcp_public_cidrs_access_enabled      = false
      private_endpoint_enforcement_enabled = true
      dynamic "cidr_blocks" {
        for_each = var.admin_ranges
        content {
          cidr_block = cidr_blocks.value
        }
      }
    }
  }

  workload_identity_config {
    workload_pool = "${var.project_id}.svc.id.goog"
  }

  database_encryption {
    state    = "ENCRYPTED"
    key_name = var.secrets_key_id
  }

  binary_authorization {
    evaluation_mode = "PROJECT_SINGLETON_POLICY_ENFORCE"
  }

  # The agent that reads the cluster for backups.
  addons_config {
    gke_backup_agent_config {
      enabled = true
    }
  }

  # Reports workload misconfigurations and known vulnerabilities in running images.
  security_posture_config {
    mode               = "BASIC"
    vulnerability_mode = "VULNERABILITY_BASIC"
  }

  enable_shielded_nodes = true
  enable_legacy_abac    = false
  master_auth {
    client_certificate_config {
      issue_client_certificate = false
    }
  }
  anonymous_authentication_config {
    mode = "LIMITED"
  }
  rbac_binding_config {
    enable_insecure_binding_system_authenticated   = false
    enable_insecure_binding_system_unauthenticated = false
  }

  # The channel chooses versions, so none is named anywhere.
  release_channel {
    channel = var.release_channel
  }
  maintenance_policy {
    recurring_window {
      start_time = "2026-01-01T${var.maintenance_window.start_time}:00Z"
      end_time   = timeadd("2026-01-01T${var.maintenance_window.start_time}:00Z", "${var.maintenance_window.hours}h")
      recurrence = "FREQ=WEEKLY;BYDAY=${join(",", var.maintenance_window.days)}"
    }
  }

  logging_config {
    enable_components = ["SYSTEM_COMPONENTS", "WORKLOADS"]
  }
  monitoring_config {
    enable_components = ["SYSTEM_COMPONENTS"]
    managed_prometheus {
      enabled = true
    }
  }
  cost_management_config {
    enabled = true
  }

  # A first pool is created and removed at once. Starting without one needs 1.36.4, and the
  # Stable channel still began with 1.35 in December 2026. The pool must not use the default
  # service account even for that short time.
  remove_default_node_pool = true
  initial_node_count       = 1
  node_config {
    service_account = var.node_service_account
    oauth_scopes    = ["https://www.googleapis.com/auth/cloud-platform"]
    shielded_instance_config {
      enable_secure_boot          = true
      enable_integrity_monitoring = true
    }
    workload_metadata_config {
      mode = "GKE_METADATA"
    }
  }

  resource_labels     = var.labels
  deletion_protection = true
  deletion_policy     = "PREVENT"

  timeouts {
    create = "60m"
    update = "60m"
  }

  lifecycle {
    prevent_destroy = true
    ignore_changes  = [node_config, initial_node_count]
  }
}
