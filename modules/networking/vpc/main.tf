# Starts without any route to the internet. The routes below are the only way out.
resource "google_compute_network" "this" {
  #checkov:skip=CKV2_GCP_18:It looks only for google_compute_firewall. The firewall module attaches a policy that denies by default.
  project                                   = var.project_id
  name                                      = var.name
  description                               = var.description
  auto_create_subnetworks                   = false
  delete_default_routes_on_create           = true
  routing_mode                              = "GLOBAL"
  network_firewall_policy_enforcement_order = "BEFORE_CLASSIC_FIREWALL"
  deletion_policy                           = "PREVENT"

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_compute_subnetwork" "this" {
  for_each = var.subnets

  project                  = var.project_id
  name                     = each.key
  network                  = google_compute_network.this.id
  region                   = each.value.region
  ip_cidr_range            = each.value.range
  private_ip_google_access = true
  deletion_policy          = "PREVENT"

  dynamic "secondary_ip_range" {
    for_each = each.value.secondary_ranges
    content {
      range_name    = secondary_ip_range.key
      ip_cidr_range = secondary_ip_range.value
    }
  }

  log_config {
    aggregation_interval = "INTERVAL_5_MIN"
    flow_sampling        = var.flow_log_sampling
    metadata             = "INCLUDE_ALL_METADATA"
  }

  lifecycle {
    prevent_destroy = true
  }
}

# Traffic to these addresses stays inside Google's network, despite the gateway's name.
resource "google_compute_route" "google_apis" {
  for_each = var.google_api_ranges

  project          = var.project_id
  name             = "${var.name}-google-apis-${replace(split("/", each.value)[0], ".", "-")}"
  description      = "Private path to Google APIs."
  network          = google_compute_network.this.id
  dest_range       = each.value
  next_hop_gateway = "default-internet-gateway"
}

resource "google_compute_route" "internet" {
  count = var.internet_route ? 1 : 0

  project          = var.project_id
  name             = "${var.name}-internet"
  description      = "Outbound internet, used by Cloud NAT."
  network          = google_compute_network.this.id
  dest_range       = "0.0.0.0/0"
  next_hop_gateway = "default-internet-gateway"
}
