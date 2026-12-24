output "zones" {
  description = "Names of the private zones by domain."
  value       = { for domain, zone in google_dns_managed_zone.google_apis : domain => zone.name }
}
