mock_provider "google" {
  mock_resource "google_logging_organization_sink" {
    defaults = { writer_identity = "serviceAccount:service-org-1@gcp-sa-logging.iam.gserviceaccount.com" }
  }
}

variables {
  organization_id = "1"
  project_id      = "customer-a-logs-x1"
  location        = "asia-south1"
  name            = "audit"
  description     = "Audit logs."
  filter          = "logName:x"
  retention_days  = 400
  writer_identity = "serviceAccount:service-org-1@gcp-sa-logging.iam.gserviceaccount.com"
}

run "collects_from_all_projects" {
  assert {
    condition     = google_logging_organization_sink.this.include_children && google_logging_organization_sink.this.intercept_children != true
    error_message = "The sink must cover every project and leave their own logs alone."
  }

  assert {
    condition     = google_logging_organization_sink.this.destination == "logging.googleapis.com/projects/customer-a-logs-x1/locations/asia-south1/buckets/audit"
    error_message = "Logs must go to the bucket created here."
  }

  assert {
    condition     = google_logging_project_bucket_config.this.locked
    error_message = "Audit logs must be locked unless a test organization says otherwise."
  }

  assert {
    condition     = google_logging_project_bucket_config.this.enable_analytics
    error_message = "Investigators must be able to query audit logs."
  }
}

run "reports_an_unexpected_writer" {
  command = plan
  variables {
    writer_identity = "serviceAccount:someone-else@example.iam.gserviceaccount.com"
  }
  expect_failures = [google_logging_organization_sink.this]
}

run "rejects_empty_filter" {
  command = plan
  variables {
    filter = " "
  }
  expect_failures = [var.filter]
}

run "rejects_unsupported_retention" {
  command = plan
  variables {
    retention_days = 4000
  }
  expect_failures = [var.retention_days]
}

run "rejects_short_retention" {
  command = plan
  variables {
    retention_days = 364
  }
  expect_failures = [var.retention_days]
}
