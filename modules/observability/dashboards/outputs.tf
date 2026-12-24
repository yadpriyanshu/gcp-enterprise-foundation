output "dashboard_ids" {
  description = "Dashboard IDs by short name."
  value       = { for key, dashboard in google_monitoring_dashboard.this : key => dashboard.id }
}
