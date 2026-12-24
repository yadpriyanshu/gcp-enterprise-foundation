# The names are spelled out instead of using the bucket's ID, so that reviewers and the
# policy check can see where logs will go before anything exists.
locals {
  destination = "logging.googleapis.com/projects/${var.project_id}/locations/${var.location}/buckets/${var.name}"
}

resource "google_logging_project_bucket_config" "this" {
  project         = var.project_id
  location        = var.location
  bucket_id       = var.name
  description     = var.description
  retention_days  = var.retention_days
  locked          = var.locked
  deletion_policy = "PREVENT"
  # Log Analytics lets investigators query audit logs with SQL, at no extra storage cost.
  enable_analytics = true

  lifecycle {
    prevent_destroy = true
  }
}

# Copies matching entries from every project, including future ones. It does not intercept
# them, so each project also keeps its own logs.
resource "google_logging_organization_sink" "this" {
  org_id           = var.organization_id
  name             = var.name
  description      = var.description
  destination      = local.destination
  filter           = var.filter
  include_children = true
  disabled         = false
  deletion_policy  = "PREVENT"

  lifecycle {
    prevent_destroy = true

    # Without this, logs would be dropped and nothing would report it.
    postcondition {
      condition     = self.writer_identity == var.writer_identity
      error_message = "Google writes these logs with another account than the one that was given access to the bucket."
    }
  }

  depends_on = [google_logging_project_bucket_config.this]
}
