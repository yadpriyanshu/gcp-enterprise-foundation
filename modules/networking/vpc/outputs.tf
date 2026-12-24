output "network_id" {
  description = "Full network name."
  value       = google_compute_network.this.id
}

output "subnets" {
  description = "Subnets by name, with their region and the names of their secondary ranges."
  value = { for name, subnet in google_compute_subnetwork.this : name => {
    id               = subnet.id
    region           = subnet.region
    secondary_ranges = sort(keys(var.subnets[name].secondary_ranges))
  } }
}
