resource "google_kms_key_ring" "this" {
  project  = var.project_id
  name     = var.name
  location = var.location

  lifecycle {
    prevent_destroy = true
  }
}

# Rotation adds a version for new data. Old versions stay, because old data still needs them.
resource "google_kms_crypto_key" "this" {
  for_each = var.keys

  key_ring                   = google_kms_key_ring.this.id
  name                       = each.key
  purpose                    = "ENCRYPT_DECRYPT"
  rotation_period            = "7776000s" # 90 days
  destroy_scheduled_duration = "2592000s" # 30 days to undo a destruction. Fixed once created.
  labels                     = var.labels
  deletion_policy            = "PREVENT"

  lifecycle {
    prevent_destroy = true
  }
}

# The key name is written out, so that the policy check can read it before the key exists.
resource "google_kms_crypto_key_iam_member" "user" {
  for_each = merge([
    for key, members in var.users : { for member in members : "${key} ${member}" => { key = key, member = member } }
  ]...)

  crypto_key_id = "projects/${var.project_id}/locations/${var.location}/keyRings/${var.name}/cryptoKeys/${each.value.key}"
  role          = "roles/cloudkms.cryptoKeyEncrypterDecrypter"
  member        = each.value.member

  depends_on = [google_kms_crypto_key.this]
}
