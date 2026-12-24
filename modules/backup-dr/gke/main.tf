# Backs up everything in one cluster to another project, and prepares the way back.
locals {
  # projects/<project>/locations/<region>/clusters/<name>
  cluster_project = split("/", var.cluster_id)[1]
  cluster_region  = split("/", var.cluster_id)[3]
}

# Allows clusters in this project and region to be backed up to the backup project.
resource "google_gke_backup_backup_channel" "this" {
  project  = local.cluster_project
  location = local.cluster_region
  name     = "foundation"
  # Google answers with the project number, so the number is sent too. A changed
  # destination then shows in every plan and in drift detection.
  destination_project = "projects/${var.project_number}"
  description         = "Backups go to a separate project. Managed by Terraform."
  labels              = var.labels
  deletion_policy     = "PREVENT"

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_gke_backup_backup_plan" "this" {
  project         = var.project_id
  location        = var.location
  name            = var.name
  cluster         = var.cluster_id
  description     = "Managed by Terraform."
  labels          = var.labels
  deactivated     = false
  deletion_policy = "PREVENT"

  # Google starts a backup whenever this target needs one, and tries again after a failure.
  backup_schedule {
    paused = false
    rpo_config {
      target_rpo_minutes = var.target_rpo_minutes
    }
  }

  retention_policy {
    backup_retain_days      = var.retention_days
    backup_delete_lock_days = var.delete_lock_days
    # Once locked, nobody can shorten retention or the deletion lock, administrators included.
    locked = var.lock_retention
  }

  backup_config {
    all_namespaces      = true
    include_volume_data = true
    include_secrets     = true
    # A backup that may not restore must fail, so that someone hears about it.
    permissive_mode = false
    encryption_key {
      gcp_kms_encryption_key = var.key_id
    }
  }

  lifecycle {
    prevent_destroy = true
  }

  # Google links the plan to this channel by itself.
  depends_on = [google_gke_backup_backup_channel.this]
}

# Created now, because an emergency is a bad time to wait for a deployment.
resource "google_gke_backup_restore_channel" "this" {
  project             = var.project_id
  location            = var.location
  name                = var.name
  destination_project = "projects/${var.cluster_project_number}"
  description         = "Backups may be restored only to the project they came from. Managed by Terraform."
  labels              = var.labels
  deletion_policy     = "PREVENT"

  lifecycle {
    prevent_destroy = true
  }
}
