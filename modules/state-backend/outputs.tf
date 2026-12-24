output "bucket_names" {
  description = "Bucket name by purpose: bootstrap-state, state, plans, records and interfaces."
  value       = { for purpose, bucket in google_storage_bucket.this : purpose => bucket.name }
}
