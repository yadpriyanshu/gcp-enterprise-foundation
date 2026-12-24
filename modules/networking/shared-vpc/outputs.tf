output "service_projects" {
  description = "Project IDs that can use the network, by key."
  value       = { for key, project in google_compute_shared_vpc_service_project.this : key => project.service_project }
}
