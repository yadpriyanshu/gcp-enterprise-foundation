output "project_ids" {
  description = "Project ID by project key."
  value       = { for key, project in google_project.this : key => project.project_id }
}

output "project_numbers" {
  description = "Project number by project key."
  value       = { for key, project in google_project.this : key => project.number }
}
