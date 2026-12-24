output "backup_plan_ids" {
  description = "Full name of the backup plan of each cluster, by environment."
  value       = { for environment, backup in module.clusters : environment => backup.backup_plan_id }
}
