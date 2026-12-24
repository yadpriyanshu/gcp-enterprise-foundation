output "alert_policy_ids" {
  description = "Alert IDs by short name."
  value       = { for key, policy in google_monitoring_alert_policy.this : key => policy.name }
}

output "log_metric_names" {
  description = "Names of the metrics that count log entries, by alert."
  value       = { for key, metric in google_logging_metric.this : key => metric.name }
}
