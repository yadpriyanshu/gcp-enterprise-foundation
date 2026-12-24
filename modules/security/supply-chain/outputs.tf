output "repository_urls" {
  description = "Addresses for pulling and pushing, by repository name."
  value       = { for name, repository in google_artifact_registry_repository.this : name => "${var.location}-docker.pkg.dev/${var.project_id}/${repository.repository_id}" }
}

output "protected_cluster_projects" {
  description = "Projects whose clusters refuse images from other sources."
  value       = [for key in sort(keys(google_binary_authorization_policy.this)) : google_binary_authorization_policy.this[key].project]
}
