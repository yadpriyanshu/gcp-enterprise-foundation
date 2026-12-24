# Extra addresses. People with billing access to the account are always told as well.
resource "google_monitoring_notification_channel" "email" {
  for_each = var.emails

  project      = var.project_id
  display_name = each.value
  type         = "email"
  labels       = { email_address = each.value }
  user_labels  = var.labels
  enabled      = true

  # An address can be removed only after the budget has stopped using it.
  lifecycle {
    create_before_destroy = true
  }
}

resource "google_billing_budget" "this" {
  billing_account = var.billing_account_id
  display_name    = var.name
  ownership_scope = "BILLING_ACCOUNT"
  deletion_policy = "PREVENT"

  # The account may also pay for things outside this organization.
  budget_filter {
    calendar_period        = "MONTH"
    credit_types_treatment = "INCLUDE_ALL_CREDITS"
    resource_ancestors     = ["organizations/${var.organization_id}"]
  }

  amount {
    specified_amount {
      currency_code = var.currency
      units         = tostring(var.amount)
    }
  }

  dynamic "threshold_rules" {
    for_each = var.thresholds
    content {
      threshold_percent = threshold_rules.value
      spend_basis       = "CURRENT_SPEND"
    }
  }

  # Warns while there is still time to act.
  threshold_rules {
    threshold_percent = 1
    spend_basis       = "FORECASTED_SPEND"
  }

  dynamic "all_updates_rule" {
    for_each = length(var.emails) > 0 ? [1] : []
    content {
      monitoring_notification_channels = [for email in sort(var.emails) : google_monitoring_notification_channel.email[email].name]
      disable_default_iam_recipients   = false
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}
