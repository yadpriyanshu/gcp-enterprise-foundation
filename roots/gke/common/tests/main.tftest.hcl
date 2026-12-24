mock_provider "google" {}

variables {
  environment = "nonprod"
  customer = {
    metadata = { customer_id = "customer-a" }
    spec = {
      projects = { cost_center = "platform", owner = "platform-team" }
      network = {
        connected_external_cidrs = ["192.168.0.0/16", "203.0.113.0/24"]
        environments             = { prod = { cidrs = ["10.0.0.0/16"] }, nonprod = { cidrs = ["10.1.0.0/16"] } }
      }
      gke = {
        location           = "asia-south1"
        release_channel    = "REGULAR"
        admin_access       = "private"
        maintenance_window = { days = ["SA"], start_time = "20:00", hours = 6 }
        node_pools         = { general = { machine_type = "e2-standard-4", min_nodes = 3, max_nodes = 9, disk_size_gb = 100 } }
      }
    }
  }
  interfaces = {
    projects  = { project_ids = { gkep = "customer-a-gkep-x1", gken = "customer-a-gken-x1" } }
    security  = { protected_cluster_projects = ["customer-a-gkep-x1", "customer-a-gken-x1"] }
    audit-kms = { key_ids = { gke = "projects/customer-a-kms-x1/locations/asia-south1/keyRings/foundation/cryptoKeys/gke" } }
  }
  network = {
    network_id = "projects/n/global/networks/nonprod"
    subnets    = { gke = { id = "projects/n/regions/asia-south1/subnetworks/gke" } }
  }
}

run "opens_the_control_plane_to_known_private_ranges" {
  assert {
    condition     = jsonencode(local.admin_ranges) == jsonencode(["10.1.0.0/16", "192.168.0.0/16"])
    error_message = "Only this environment and private connected ranges may reach the control plane."
  }

  assert {
    condition     = local.node_account == "gke-nodes@customer-a-gken-x1.iam.gserviceaccount.com"
    error_message = "Nodes must use the account made for them."
  }
}

run "refuses_a_project_without_image_rules" {
  command = plan
  variables {
    interfaces = {
      projects  = { project_ids = { gken = "customer-a-gken-x1" } }
      audit-kms = { key_ids = { gke = "k" } }
      security  = { protected_cluster_projects = ["customer-a-gkep-x1"] }
    }
  }
  expect_failures = [var.interfaces]
}
