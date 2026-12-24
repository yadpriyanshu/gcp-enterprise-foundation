output "policy_id" {
  description = "Full name of the firewall policy."
  value       = google_compute_network_firewall_policy.this.id
}

output "cluster_ranges" {
  description = "Ranges whose cluster traffic the policy allows. Empty without a cluster."
  value       = var.cluster_ranges
}
