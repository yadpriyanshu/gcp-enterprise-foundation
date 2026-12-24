locals {
  conditions = merge(
    {
      for key, alert in var.log_alerts : key => {
        filter   = "metric.type=\"logging.googleapis.com/user/${google_logging_metric.this[key].name}\" AND resource.type=\"logging_bucket\""
        group_by = alert.silence == null ? ["metric.label.principal"] : []
        period   = alert.silence == null ? "600s" : "7200s" # Log entries can arrive up to 10 minutes late.
        silence  = alert.silence
        reducer  = "REDUCE_SUM"
        content  = <<-EOT
          ${alert.instructions}

          ${alert.silence == null ? "**Who:** $${metric.label.principal}" : "**Who:** nobody, no entry arrived."}

          To see the entries, open Logs Explorer, choose the log bucket `${var.log_bucket}`, and search for:

          ```
          ${alert.filter}
          ```
        EOT
      }
    },
    {
      for key, alert in var.metric_alerts : key => {
        filter   = alert.filter
        group_by = alert.group_by
        period   = alert.period
        silence  = alert.silence
        reducer  = alert.reducer
        content  = alert.instructions
      }
    },
  )
  alerts = merge(
    { for key, alert in var.log_alerts : key => { title = alert.title, severity = alert.severity } },
    { for key, alert in var.metric_alerts : key => { title = alert.title, severity = alert.severity } },
  )
}

# Lets one project see the metrics of the others.
resource "google_monitoring_monitored_project" "this" {
  for_each = var.monitored_projects

  metrics_scope = var.project_id
  name          = each.value
}

resource "google_monitoring_notification_channel" "email" {
  for_each = var.emails

  project      = var.project_id
  display_name = each.value
  type         = "email"
  labels       = { email_address = each.value }
  user_labels  = var.labels
  enabled      = true

  # An address can be removed only after the alerts have stopped using it.
  lifecycle {
    create_before_destroy = true
  }
}

# Counts matching entries as they reach the bucket, whichever project wrote them.
resource "google_logging_metric" "this" {
  for_each = var.log_alerts

  project          = var.project_id
  name             = "foundation-${each.key}"
  description      = "${each.value.title}. Managed by Terraform."
  bucket_name      = var.log_bucket
  filter           = each.value.filter
  disabled         = false
  label_extractors = { principal = "EXTRACT(protoPayload.authenticationInfo.principalEmail)" }
  deletion_policy  = "PREVENT"

  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
    unit        = "1"
    labels {
      key         = "principal"
      value_type  = "STRING"
      description = "Who did it."
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_monitoring_alert_policy" "this" {
  for_each = local.alerts

  project               = var.project_id
  display_name          = each.value.title
  combiner              = "OR"
  severity              = each.value.severity
  enabled               = true
  notification_channels = [for email in sort(var.emails) : google_monitoring_notification_channel.email[email].name]
  user_labels           = merge(var.labels, { alert = each.key })
  deletion_policy       = "PREVENT"

  conditions {
    display_name = each.value.title

    dynamic "condition_threshold" {
      for_each = local.conditions[each.key].silence == null ? [local.conditions[each.key]] : []
      content {
        filter          = condition_threshold.value.filter
        comparison      = "COMPARISON_GT"
        threshold_value = 0
        duration        = "0s"
        aggregations {
          alignment_period     = condition_threshold.value.period
          per_series_aligner   = "ALIGN_SUM"
          cross_series_reducer = condition_threshold.value.reducer
          group_by_fields      = condition_threshold.value.group_by
        }
      }
    }

    dynamic "condition_absent" {
      for_each = local.conditions[each.key].silence == null ? [] : [local.conditions[each.key]]
      content {
        filter   = condition_absent.value.filter
        duration = condition_absent.value.silence
        aggregations {
          alignment_period     = condition_absent.value.period
          per_series_aligner   = "ALIGN_SUM"
          cross_series_reducer = condition_absent.value.reducer
          group_by_fields      = condition_absent.value.group_by
        }
      }
    }
  }

  # While an alert is open, more events of the same kind send no new email. Closing it after
  # the shortest time that Google allows means the next event is reported again.
  alert_strategy {
    auto_close = "1800s"
  }

  documentation {
    subject   = "[${each.value.severity}] ${each.value.title}"
    content   = trimspace(local.conditions[each.key].content)
    mime_type = "text/markdown"
  }

  lifecycle {
    prevent_destroy = true
  }

  depends_on = [google_monitoring_monitored_project.this]
}
