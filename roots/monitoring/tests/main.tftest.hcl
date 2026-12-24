mock_provider "google" {}

variables {
  customer = {
    metadata = { customer_id = "customer-a" }
    spec = {
      organization = { organization_id = "123456789012" }
      projects     = { id_suffix = "x1", cost_center = "platform", owner = "platform-team" }
      access       = { break_glass_accounts = ["bg2@example.com", "bg1@example.com"] }
      monitoring   = { alert_emails = ["alerts@example.com"] }
      gke          = { enabled = true }
      backup       = { profile = "CRITICAL" }
    }
  }
  interfaces = {
    projects  = { project_ids = { logs = "customer-a-logs-x1", sec = "customer-a-sec-x1" } }
    audit-kms = { audit_bucket_id = "projects/customer-a-logs-x1/locations/asia-south1/buckets/audit" }
    security  = { findings_topic_id = "projects/customer-a-sec-x1/topics/security-findings" }
  }
}

run "builds_every_alert" {
  assert {
    condition     = length(output.alert_policy_ids) == length(local.baseline) + 4
    error_message = "Expected the whole baseline, findings, missing audit logs, and failed and stopped backups."
  }

  assert {
    condition     = endswith(local.filters["break-glass-used"], "(\"bg1@example.com\" OR \"bg2@example.com\")")
    error_message = "Every emergency account must be watched."
  }

  assert {
    condition     = !strcontains(join("", [for key, filter in local.filters : filter]), "{") && strcontains(local.filters["manual-change"], "organizations/123456789012|")
    error_message = "Every placeholder must be filled in."
  }

  assert {
    condition     = strcontains(local.topic_volume, "topic_id=\"security-findings\"") && strcontains(local.topic_volume, "project_id=\"customer-a-sec-x1\"")
    error_message = "The findings alert must watch the published topic."
  }
}

run "without_findings_or_emergency_accounts" {
  state_key = "without"
  variables {
    customer = {
      metadata = { customer_id = "customer-a" }
      spec = {
        organization = { organization_id = "123456789012" }
        projects     = { id_suffix = "x1", cost_center = "platform", owner = "platform-team" }
        access       = { break_glass_accounts = [] }
        monitoring   = { alert_emails = ["alerts@example.com"] }
        gke          = { enabled = false }
        backup       = { profile = "CRITICAL" }
      }
    }
    interfaces = {
      projects  = { project_ids = { logs = "customer-a-logs-x1", sec = "customer-a-sec-x1" } }
      audit-kms = { audit_bucket_id = "projects/customer-a-logs-x1/locations/asia-south1/buckets/audit" }
      security  = {}
    }
  }
  assert {
    condition     = length(setintersection(keys(output.alert_policy_ids), ["break-glass-used", "security-findings"])) == 0 && length(output.alert_policy_ids) == length(local.baseline)
    error_message = "Alerts that cannot fire must not suggest protection."
  }
}
