# Findings are published here. The topic keeps them, so a subscriber added later can still
# read those from the past days.
resource "google_pubsub_topic" "findings" {
  #checkov:skip=CKV_GCP_83:Google-managed keys encrypt it. A lost customer key would silence every alert.
  project                    = var.project_id
  name                       = var.name
  labels                     = var.labels
  message_retention_duration = "604800s" # 7 days
  deletion_policy            = "PREVENT"

  message_storage_policy {
    allowed_persistence_regions = var.regions
  }

  lifecycle {
    prevent_destroy = true
  }
}

# Google gives its own notification account access to the topic when this is created.
resource "google_scc_v2_organization_notification_config" "this" {
  organization    = var.organization_id
  location        = "global"
  config_id       = var.name
  description     = "Serious findings in the whole organization. Managed by Terraform."
  pubsub_topic    = google_pubsub_topic.findings.id
  deletion_policy = "PREVENT"

  streaming_config {
    filter = "state = \"ACTIVE\" AND (severity = \"HIGH\" OR severity = \"CRITICAL\")"
  }

  lifecycle {
    prevent_destroy = true
  }
}
