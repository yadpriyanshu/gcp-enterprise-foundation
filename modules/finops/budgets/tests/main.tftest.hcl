mock_provider "google" {}

variables {
  billing_account_id = "AAAAAA-BBBBBB-CCCCCC"
  organization_id    = "123456789012"
  project_id         = "customer-a-fin-x1"
  name               = "budget"
  amount             = 3000
  currency           = "INR"
  thresholds         = [0.5, 1]
}

run "warns_early_and_counts_only_this_organization" {
  assert {
    condition     = jsonencode([for rule in google_billing_budget.this.threshold_rules : [rule.threshold_percent, rule.spend_basis]]) == jsonencode([[0.5, "CURRENT_SPEND"], [1, "CURRENT_SPEND"], [1, "FORECASTED_SPEND"]])
    error_message = "Every threshold and the forecast must send an email."
  }

  assert {
    condition     = tolist(google_billing_budget.this.budget_filter[0].resource_ancestors) == tolist(["organizations/123456789012"])
    error_message = "Other organizations must not be counted."
  }
}

run "adds_addresses_without_replacing_billing_people" {
  variables {
    emails = ["b@example.com", "a@example.com"]
  }
  assert {
    condition     = length(google_billing_budget.this.all_updates_rule[0].monitoring_notification_channels) == 2 && google_billing_budget.this.all_updates_rule[0].disable_default_iam_recipients == false
    error_message = "Both addresses and the billing administrators must be told."
  }
}

run "refuses_a_silent_budget" {
  command = plan
  variables {
    thresholds = []
  }
  expect_failures = [var.thresholds]
}

run "refuses_six_addresses" {
  command = plan
  variables {
    emails = ["a@x.co", "b@x.co", "c@x.co", "d@x.co", "e@x.co", "f@x.co"]
  }
  expect_failures = [var.emails]
}
