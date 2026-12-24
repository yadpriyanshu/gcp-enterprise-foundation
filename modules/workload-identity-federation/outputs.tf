output "provider_name" {
  description = "Full provider name that GitHub jobs use to authenticate."
  value       = "projects/${var.project_number}/locations/global/workloadIdentityPools/${google_iam_workload_identity_pool.this.workload_identity_pool_id}/providers/${google_iam_workload_identity_pool_provider.github.workload_identity_pool_provider_id}"
}

output "environment_principals" {
  description = "Principal identifier for jobs in each environment."
  value = {
    for name in var.environments :
    name => "principalSet://iam.googleapis.com/projects/${var.project_number}/locations/global/workloadIdentityPools/${google_iam_workload_identity_pool.this.workload_identity_pool_id}/attribute.environment/${name}"
  }
}

output "attribute_condition" {
  description = "The complete condition, for review and testing."
  value       = local.condition
}
