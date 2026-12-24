mock_provider "google" {
  mock_resource "google_logging_organization_sink" {
    defaults = { writer_identity = "serviceAccount:service-org-123456789012@gcp-sa-logging.iam.gserviceaccount.com" }
  }
}

variables {
  customer = {
    metadata = { customer_id = "customer-a" }
    spec = {
      gke          = { enabled = true, environments = ["nonprod"] }
      organization = { organization_id = "123456789012" }
      regions      = { primary = "asia-south1" }
      backup       = { cross_region = true, location = "asia-south2" }
      projects     = { cost_center = "platform", owner = "platform-team" }
      audit_logs   = { retention_days = 400, lock_retention = false }
    }
  }
  interfaces = { projects = { project_ids = { logs = "customer-a-logs-x1", kms = "customer-a-kms-x1" }, project_numbers = { gken = "12", bkup = "34", sec = "56" } } }
}

run "publishes_bucket_and_keys" {
  assert {
    condition     = jsonencode(keys(output.key_ids)) == jsonencode(["backup", "data", "gke"])
    error_message = "Later roots look keys up by these names."
  }

  assert {
    condition     = jsonencode(local.cluster_accounts) == jsonencode(["serviceAccount:service-12@container-engine-robot.iam.gserviceaccount.com"])
    error_message = "Only Google's cluster account may use a key, and only the one for clusters."
  }

  assert {
    condition     = output.audit_bucket_id != "" && output.audit_sink_id != ""
    error_message = "The audit log bucket and sink must be published."
  }
}
