mock_provider "google" {}

variables {
  customer = {
    metadata = { customer_id = "customer-a" }
    spec = {
      projects = { cost_center = "platform", owner = "platform-team" }
      network = {
        connected_external_cidrs = []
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
    "networking/nonprod" = {
      network_id = "projects/n/global/networks/nonprod"
      subnets    = { gke = { id = "projects/n/regions/asia-south1/subnetworks/gke" } }
    }
  }
}

run "builds_only_its_own_cluster" {
  assert {
    condition     = output.workload_pool == "customer-a-gken-x1.svc.id.goog"
    error_message = "This root must build the nonprod cluster in its own project."
  }
}
