mock_provider "google" {
  override_data {
    target = data.google_logging_organization_settings.this
    values = { logging_service_account_id = "service-org-123456789012@gcp-sa-logging.iam.gserviceaccount.com" }
  }
}

variables {
  identity_project_id = "customer-a-iden-x1"
  customer = {
    spec = { gke = { enabled = true, environments = ["prod", "nonprod"] }, organization = { organization_id = "123456789012" }, access = { groups = {
      auditors           = "auditors@example.com"
      security_admins    = "auditors@example.com"
      cluster_admins     = "clusters@example.com"
      recovery_admins    = "recovery@example.com"
      platform_engineers = null
    } } }
  }
  interfaces = {
    hierarchy = { folder_ids = { security = "1", networking = "2", production = "3", nonproduction = "4", sandbox = "5" } }
    projects = {
      project_ids     = { for key in ["sec", "logs", "kms", "fin", "netp", "netn", "gkep", "gken", "bkup"] : key => "customer-a-${key}-x1" }
      project_numbers = { gkep = "11", gken = "12", bkup = "13" }
    }
  }
}

run "grants_only_what_is_designed" {
  command = plan

  assert {
    condition     = length(local.deployer_grants) == 44
    error_message = "Expected 22 apply grants and 22 plan grants."
  }

  # Two for each cluster, two for the audit log writer and two for cluster administrators.
  # Five for Google's backup accounts and three for the people who restore.
  # Six for auditors and two for security admins, both of which auditors already have.
  assert {
    condition     = length(module.grants.scopes) == 44 + 4 + 2 + 2 + 6 + 5 + 3
    error_message = "Groups must be granted once, and unset groups not at all."
  }

  assert {
    condition = jsonencode(local.cluster_grants[1]) == jsonencode({
      member = "serviceAccount:service-12@container-engine-robot.iam.gserviceaccount.com"
      role   = "roles/container.hostServiceAgentUser"
      scope  = "projects/customer-a-netn-x1"
    })
    error_message = "Google's cluster account must reach only the network of its own environment."
  }

  assert {
    condition     = output.deployers == tolist(["finops", "gke", "networking", "observability", "security"])
    error_message = "Only functions that received access may be published."
  }
}
