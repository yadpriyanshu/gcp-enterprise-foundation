resource "google_compute_router" "this" {
  for_each = var.regions

  project = var.project_id
  name    = "nat-${each.value}"
  region  = each.value
  network = var.network_id
}

# Lets machines without external addresses open connections to the internet. Nothing can
# connect inwards through it. Ports grow with demand, so one busy machine does not run out.
resource "google_compute_router_nat" "this" {
  for_each = var.regions

  project                             = var.project_id
  name                                = "nat-${each.value}"
  region                              = each.value
  router                              = google_compute_router.this[each.value].name
  nat_ip_allocate_option              = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat  = "ALL_SUBNETWORKS_ALL_IP_RANGES"
  enable_dynamic_port_allocation      = true
  enable_endpoint_independent_mapping = false
  min_ports_per_vm                    = 64
  max_ports_per_vm                    = 4096

  log_config {
    enable = true
    filter = "ERRORS_ONLY"
  }
}
