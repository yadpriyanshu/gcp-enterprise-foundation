output "findings_topic_id" {
  description = "Topic that receives serious security findings. Null if they are switched off."
  value       = one(module.findings[*].topic_id)
}

output "secret_ids" {
  description = "Full secret names by short name. Never values."
  value       = module.secrets.secret_ids
}

output "image_repository_urls" {
  description = "Addresses of the container image repositories by name."
  value       = module.images.repository_urls
}

output "protected_cluster_projects" {
  description = "Projects whose clusters refuse images from other sources. The gke roots build nowhere else."
  value       = module.images.protected_cluster_projects
}
