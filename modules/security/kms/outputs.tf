output "key_ids" {
  description = "Full key names by key."
  value       = { for name, key in google_kms_crypto_key.this : name => key.id }
}
