mock_provider "google" {}

variables {
  project_id         = "customer-a-logs-x1"
  monitored_projects = ["customer-a-sec-x1"]
  log_bucket         = "projects/customer-a-logs-x1/locations/asia-south1/buckets/audit"
  emails             = ["a@example.com", "b@example.com"]
  labels             = { owner = "platform-team" }
  log_alerts = {
    deleted = { title = "Deleted", severity = "CRITICAL", filter = "protoPayload.methodName=\"x\"", instructions = "Restore it." }
    stopped = { title = "Stopped", severity = "ERROR", filter = "protoPayload.methodName=\"z\"", instructions = "Start it.", silence = "75600s" }
  }
  metric_alerts = {
    quiet = { title = "Quiet", severity = "CRITICAL", filter = "metric.type=\"y\"", period = "7200s", silence = "75600s", instructions = "Look." }
  }
}

run "tells_everyone_about_one_entry" {
  assert {
    condition     = alltrue([for policy in google_monitoring_alert_policy.this : length(policy.notification_channels) == 2 && policy.enabled])
    error_message = "Every alert must reach every address."
  }

  assert {
    condition     = google_monitoring_alert_policy.this["deleted"].conditions[0].condition_threshold[0].threshold_value == 0 && strcontains(google_monitoring_alert_policy.this["deleted"].conditions[0].condition_threshold[0].filter, "/user/foundation-deleted\"")
    error_message = "One matching entry must be enough."
  }

  assert {
    condition     = google_logging_metric.this["deleted"].bucket_name == var.log_bucket
    error_message = "Entries of the whole organization are only in the bucket."
  }

  assert {
    condition     = strcontains(google_monitoring_alert_policy.this["deleted"].documentation[0].content, "$${metric.label.principal}") && startswith(google_monitoring_alert_policy.this["deleted"].documentation[0].content, "Restore it.")
    error_message = "The email must say what to do and who did it."
  }

  assert {
    condition     = google_monitoring_alert_policy.this["quiet"].conditions[0].condition_absent[0].duration == "75600s" && length(google_monitoring_alert_policy.this["quiet"].conditions[0].condition_threshold) == 0
    error_message = "Missing data must raise an alert."
  }
}

run "notices_that_entries_stopped" {
  assert {
    condition     = google_monitoring_alert_policy.this["stopped"].conditions[0].condition_absent[0].duration == "75600s" && length(google_monitoring_alert_policy.this["stopped"].conditions[0].condition_threshold) == 0
    error_message = "Missing entries must raise an alert."
  }

  assert {
    condition     = length(google_monitoring_alert_policy.this["stopped"].conditions[0].condition_absent[0].aggregations[0].group_by_fields) == 0 && !strcontains(google_monitoring_alert_policy.this["stopped"].documentation[0].content, "metric.label")
    error_message = "Silence has no author, so it must not be counted for each one."
  }
}

run "needs_an_address" {
  command = plan
  variables {
    emails = []
  }
  expect_failures = [var.emails]
}

run "needs_instructions" {
  command = plan
  variables {
    log_alerts = { x = { title = "X", severity = "CRITICAL", filter = "x", instructions = " " } }
  }
  expect_failures = [var.log_alerts]
}
