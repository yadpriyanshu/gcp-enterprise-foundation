# Records every lookup, which often gives the first sign of a compromised machine.
resource "google_dns_policy" "this" {
  project        = var.project_id
  name           = var.name
  description    = "Records DNS lookups. Managed by Terraform."
  enable_logging = true

  networks {
    network_url = var.network_id
  }
}

# Resolves Google API names to private addresses, only for this network.
resource "google_dns_managed_zone" "google_apis" {
  for_each = var.google_api_domains

  project     = var.project_id
  name        = "google-apis-${replace(each.key, ".", "-")}"
  dns_name    = "${each.key}."
  description = "Private addresses for ${each.key}."
  visibility  = "private"
  labels      = var.labels

  private_visibility_config {
    networks {
      network_url = var.network_id
    }
  }
}

resource "google_dns_record_set" "address" {
  for_each = var.google_api_domains

  project      = var.project_id
  managed_zone = google_dns_managed_zone.google_apis[each.key].name
  name         = "${each.value}."
  type         = "A"
  ttl          = 300
  rrdatas      = var.google_api_addresses
}

resource "google_dns_record_set" "wildcard" {
  for_each = var.google_api_domains

  project      = var.project_id
  managed_zone = google_dns_managed_zone.google_apis[each.key].name
  name         = "*.${each.key}."
  type         = "CNAME"
  ttl          = 300
  rrdatas      = ["${each.value}."]
}
