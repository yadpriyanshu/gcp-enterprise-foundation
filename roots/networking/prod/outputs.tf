output "host_project_id" {
  description = "Project that holds the network."
  value       = module.network.host_project_id
}

output "network_id" {
  description = "Full network name."
  value       = module.network.network_id
}

output "subnets" {
  description = "Subnets by name, with their region and the names of their secondary ranges."
  value       = module.network.subnets
}

output "service_projects" {
  description = "Projects that can use the network, by key."
  value       = module.network.service_projects
}
