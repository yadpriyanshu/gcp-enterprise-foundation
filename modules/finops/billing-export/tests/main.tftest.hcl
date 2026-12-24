mock_provider "google" {}

variables {
  project_id = "customer-a-fin-x1"
  location   = "asia-south1"
  labels     = { owner = "platform-team" }
}

run "keeps_cost_data" {
  assert {
    condition     = google_bigquery_dataset.this.delete_contents_on_destroy == false && google_bigquery_dataset.this.deletion_policy == "PREVENT"
    error_message = "Cost data cannot be exported again, so it must not be deleted."
  }

  assert {
    condition     = google_bigquery_dataset.this.labels["owner"] == "platform-team" && google_bigquery_dataset.this.labels["data_classification"] == "internal"
    error_message = "Labels must be kept."
  }
}
