output "audit_bucket_id" {
  description = "Log bucket that holds the organization's audit logs."
  value       = module.audit_logs.bucket_id
}

output "audit_sink_id" {
  description = "Organization sink that fills the audit log bucket."
  value       = module.audit_logs.sink_id
}

output "key_ids" {
  description = "Encryption keys by purpose: backup, data and gke. The backup key is in the region of the backups."
  value       = merge(module.keys.key_ids, one(module.backup_keys[*].key_ids))
}
