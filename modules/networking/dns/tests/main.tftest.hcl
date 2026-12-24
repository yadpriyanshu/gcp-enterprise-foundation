mock_provider "google" {}

variables {
  project_id           = "customer-a-netp-x1"
  name                 = "prod"
  network_id           = "projects/customer-a-netp-x1/global/networks/prod"
  google_api_domains   = { "googleapis.com" = "private.googleapis.com", "pkg.dev" = "pkg.dev" }
  google_api_addresses = ["199.36.153.8", "199.36.153.9"]
  labels               = { owner = "platform-team" }
}

run "answers_privately" {
  assert {
    condition     = alltrue([for zone in google_dns_managed_zone.google_apis : zone.visibility == "private"])
    error_message = "Zones must never be public."
  }

  assert {
    condition     = google_dns_record_set.wildcard["googleapis.com"].name == "*.googleapis.com." && one(google_dns_record_set.wildcard["googleapis.com"].rrdatas) == "private.googleapis.com."
    error_message = "Every API name must lead to the private addresses."
  }

  assert {
    condition     = google_dns_policy.this.enable_logging
    error_message = "Lookups must be recorded."
  }
}
