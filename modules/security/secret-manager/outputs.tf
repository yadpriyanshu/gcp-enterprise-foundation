output "secret_ids" {
  description = "Full secret names by short name."
  value       = { for name, secret in google_secret_manager_secret.this : name => secret.id }
}
