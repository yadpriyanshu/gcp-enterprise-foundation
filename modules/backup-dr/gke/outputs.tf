output "backup_plan_id" {
  description = "Full name of the backup plan."
  value       = google_gke_backup_backup_plan.this.id
}

output "lock_retention" {
  description = "Whether retention of the plan is locked."
  value       = var.lock_retention
}

output "restore_destination" {
  description = "The only project backups may be restored to."
  value       = google_gke_backup_restore_channel.this.destination_project
}
