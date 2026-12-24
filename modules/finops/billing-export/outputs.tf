output "dataset_id" {
  description = "Full name of the dataset, as projects/PROJECT/datasets/NAME."
  value       = google_bigquery_dataset.this.id
}

output "location" {
  description = "Region of the dataset."
  value       = google_bigquery_dataset.this.location
}
