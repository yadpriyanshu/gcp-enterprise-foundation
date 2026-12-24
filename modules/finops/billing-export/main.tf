# Google writes the cost data once someone switches the export on in the console. It then adds
# its own account as an owner of the dataset, so access is deliberately not managed here.
resource "google_bigquery_dataset" "this" {
  #checkov:skip=CKV_GCP_81:Project-level cost data is classed as internal, and a lost key would stop the export
  project                    = var.project_id
  dataset_id                 = var.dataset_id
  friendly_name              = "Billing export"
  description                = "Cost data of the billing account, written by Google. Managed by Terraform."
  location                   = var.location
  labels                     = merge(var.labels, { data_classification = "internal" })
  delete_contents_on_destroy = false
  deletion_policy            = "PREVENT"

  lifecycle {
    prevent_destroy = true
  }
}
