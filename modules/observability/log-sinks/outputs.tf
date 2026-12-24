output "bucket_id" {
  description = "Full name of the log bucket."
  value       = google_logging_project_bucket_config.this.id
}

output "sink_id" {
  description = "Full name of the organization sink."
  value       = google_logging_organization_sink.this.id
}
