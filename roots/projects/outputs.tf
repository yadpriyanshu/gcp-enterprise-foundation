output "project_ids" {
  description = "Project ID by project key, published for later roots."
  value       = module.projects.project_ids
}

output "project_numbers" {
  description = "Project number by project key, published for later roots."
  value       = module.projects.project_numbers
}
