output "alert_policy_ids" {
  description = "Alert IDs by short name."
  value       = module.alerting.alert_policy_ids
}

output "dashboard_ids" {
  description = "Dashboard IDs by short name."
  value       = module.dashboards.dashboard_ids
}
