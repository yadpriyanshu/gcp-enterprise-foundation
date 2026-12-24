mock_provider "google" {}

variables {
  organization_id = "123456789012"
  project_id      = "customer-a-sec-x1"
  name            = "security-findings"
  regions         = ["asia-south1"]
  labels          = { owner = "platform-team" }
}

run "publishes_serious_findings" {
  assert {
    condition     = strcontains(google_scc_v2_organization_notification_config.this.streaming_config[0].filter, "CRITICAL")
    error_message = "Critical findings must be published."
  }

  assert {
    condition     = google_scc_v2_organization_notification_config.this.pubsub_topic == google_pubsub_topic.findings.id && google_pubsub_topic.findings.message_retention_duration == "604800s"
    error_message = "Findings must reach the topic and stay there for a week."
  }
}

run "needs_a_region" {
  command = plan
  variables {
    regions = []
  }
  expect_failures = [var.regions]
}
