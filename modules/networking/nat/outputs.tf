output "regions" {
  description = "Regions with outbound internet."
  value       = sort([for nat in google_compute_router_nat.this : nat.region])
}
