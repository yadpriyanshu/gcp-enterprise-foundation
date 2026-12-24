output "emails" {
  description = "Service account email by account ID."
  value       = { for id, account in google_service_account.this : id => account.email }
}

output "members" {
  description = "IAM member string by account ID."
  value       = { for id, account in google_service_account.this : id => "serviceAccount:${account.email}" }
}
