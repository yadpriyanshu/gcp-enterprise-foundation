output "bucket_names" {
  description = "Buckets for state, plans, records and interfaces."
  value       = module.state_backend.bucket_names
}

output "workload_identity_provider" {
  description = "Provider name for the customer repository's workflow configuration."
  value       = module.federation.provider_name
}

output "service_account_emails" {
  description = "Deployment account emails for the customer repository's workflow configuration."
  value       = module.service_accounts.emails
}

output "pipeline_config" {
  description = "Content of pipeline.yaml in the customer repository. It holds no secrets."
  value = yamlencode({
    customer_id                = var.customer_id
    identity_project_id        = google_project.this["identity"].project_id
    state_project_id           = google_project.this["state"].project_id
    workload_identity_provider = module.federation.provider_name
  })
}

output "federation_condition" {
  description = "The condition a GitHub token must satisfy. The customer should review it."
  value       = module.federation.attribute_condition
}
