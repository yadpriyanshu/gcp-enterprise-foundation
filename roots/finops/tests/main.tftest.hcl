mock_provider "google" {}

variables {
  customer = {
    metadata = { customer_id = "customer-a" }
    spec = {
      organization = { organization_id = "123456789012", billing_account_id = "AAAAAA-BBBBBB-CCCCCC" }
      regions      = { primary = "asia-south1" }
      projects     = { cost_center = "platform", owner = "platform-team" }
      finops       = { budget_amount = 3000, currency = "INR", alert_thresholds = [0.5, 1], alert_emails = [] }
    }
  }
  interfaces = { projects = { project_ids = { fin = "customer-a-fin-x1" } } }
}

run "uses_the_primary_region_by_default" {
  assert {
    condition     = module.billing_export.location == "asia-south1"
    error_message = "The primary region is the default."
  }
}

run "uses_the_chosen_region" {
  state_key = "chosen"
  variables {
    customer = {
      metadata = { customer_id = "customer-a" }
      spec = {
        organization = { organization_id = "123456789012", billing_account_id = "AAAAAA-BBBBBB-CCCCCC" }
        regions      = { primary = "asia-south2" }
        projects     = { cost_center = "platform", owner = "platform-team" }
        finops       = { budget_amount = 3000, currency = "INR", alert_thresholds = [1], alert_emails = ["f@example.com"], export_location = "asia-south1" }
      }
    }
  }
  assert {
    condition     = module.billing_export.location == "asia-south1"
    error_message = "Google supports only some regions, so another one can be chosen."
  }
}
