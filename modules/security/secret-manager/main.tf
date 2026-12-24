# Creates empty secrets. Values never pass through Terraform, because state and plans would
# keep them in readable form. The people in "value_managers" add them directly.
resource "google_secret_manager_secret" "this" {
  for_each = var.secrets

  project             = var.project_id
  secret_id           = each.key
  labels              = var.labels
  version_destroy_ttl = "2592000s" # 30 days to undo the destruction of a value.
  deletion_protection = true
  deletion_policy     = "PREVENT"

  # Automatic replication could store a value outside the allowed regions.
  replication {
    user_managed {
      replicas {
        location = var.location
        dynamic "customer_managed_encryption" {
          for_each = var.kms_key_id == null ? [] : [var.kms_key_id]
          content {
            kms_key_name = customer_managed_encryption.value
          }
        }
      }
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_secret_manager_secret_iam_member" "reader" {
  for_each = merge([
    for name, secret in var.secrets : { for member in secret.readers : "${name} ${member}" => { secret = name, member = member } }
  ]...)

  project   = var.project_id
  secret_id = google_secret_manager_secret.this[each.value.secret].secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = each.value.member
}

# This role can add a value but cannot read one. A secret may name its own managers.
resource "google_secret_manager_secret_iam_member" "value_manager" {
  for_each = merge([
    for name, secret in var.secrets : {
      for member in secret.value_managers == null ? var.value_managers : secret.value_managers : "${name} ${member}" => { secret = name, member = member }
    }
  ]...)

  project   = var.project_id
  secret_id = google_secret_manager_secret.this[each.value.secret].secret_id
  role      = "roles/secretmanager.secretVersionAdder"
  member    = each.value.member
}
