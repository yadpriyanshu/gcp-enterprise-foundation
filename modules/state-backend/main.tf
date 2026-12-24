locals {
  day_seconds = 86400

  # Interface files are separate from records: the retention policy that protects
  # records would stop an interface file from ever being updated.
  buckets = {
    bootstrap-state = { versioning = true, soft_delete_days = 90, delete_after_days = null, retention_days = null }
    state           = { versioning = true, soft_delete_days = 90, delete_after_days = null, retention_days = null }
    interfaces      = { versioning = true, soft_delete_days = 30, delete_after_days = null, retention_days = null }
    records         = { versioning = false, soft_delete_days = 30, delete_after_days = null, retention_days = var.record_retention_days }

    # Soft delete is off, otherwise expired plans would stay recoverable.
    plans = { versioning = false, soft_delete_days = 0, delete_after_days = var.plan_retention_days, retention_days = null }
  }

  # Access is granted on one managed folder per root, never on a whole bucket.
  # The bootstrap-state bucket is absent, so no pipeline identity can reach it.
  folder_grants = {
    state      = { plan = "roles/storage.objectViewer", apply = "roles/storage.objectUser" }
    plans      = { plan = "roles/storage.objectCreator", apply = "roles/storage.objectViewer" }
    records    = { apply = "roles/storage.objectCreator" }
    interfaces = { apply = "roles/storage.objectUser" }
  }

  folders = merge([
    for bucket in keys(local.folder_grants) : {
      for root in keys(var.roots) : "${bucket}/${root}" => { bucket = bucket, root = root }
    }
  ]...)

  grants = merge([
    for key, folder in local.folders : {
      for phase, role in local.folder_grants[folder.bucket] : "${key} ${phase}" => {
        folder = key
        role   = role
        member = phase == "plan" ? var.roots[folder.root].plan_member : var.roots[folder.root].apply_member
      }
    }
  ]...)

  # Configurable dual-region placement: both regions stay inside the same multi-region,
  # and therefore inside the same jurisdiction, while losing one region loses no state.
  multi_region = { asia = "ASIA", europe = "EU", us = "US" }
  dual_region  = var.secondary_location != null
}

resource "google_storage_bucket" "this" {
  #checkov:skip=CKV_GCP_62:Data Access audit logs on the project record object access instead
  #checkov:skip=CKV_GCP_78:State is versioned; records use retention and expired plans must not survive
  for_each = local.buckets

  project                     = var.project_id
  name                        = "${var.project_id}-${each.key}"
  location                    = local.dual_region ? local.multi_region[split("-", var.location)[0]] : var.location
  rpo                         = local.dual_region && var.turbo_replication ? "ASYNC_TURBO" : null
  labels                      = var.labels
  force_destroy               = false
  public_access_prevention    = "enforced"
  uniform_bucket_level_access = true

  dynamic "custom_placement_config" {
    for_each = local.dual_region ? [1] : []
    content {
      data_locations = [upper(var.location), upper(var.secondary_location)]
    }
  }

  # Records are protected by retention instead, and expired plans must not survive as
  # old versions. Tests require versioning on both state buckets.
  #trivy:ignore:GCP-0078
  versioning {
    enabled = each.value.versioning
  }

  soft_delete_policy {
    retention_duration_seconds = each.value.soft_delete_days * local.day_seconds
  }

  dynamic "retention_policy" {
    for_each = each.value.retention_days == null ? [] : [each.value.retention_days]
    content {
      retention_period = tostring(retention_policy.value * local.day_seconds)

      # Locking cannot be undone, so it needs a separate customer decision.
      is_locked = var.lock_record_retention
    }
  }

  dynamic "lifecycle_rule" {
    for_each = each.value.delete_after_days == null ? [] : [each.value.delete_after_days]
    content {
      action {
        type = "Delete"
      }
      condition {
        age = lifecycle_rule.value
      }
    }
  }

  # Old state versions are the way back from a bad apply, so they are kept for a year and
  # never thinned below 50. Without a limit they would grow for ever.
  dynamic "lifecycle_rule" {
    for_each = each.value.versioning ? [1] : []
    content {
      action {
        type = "Delete"
      }
      condition {
        with_state                 = "ARCHIVED"
        days_since_noncurrent_time = var.noncurrent_version_days
        num_newer_versions         = 50
      }
    }
  }

  dynamic "encryption" {
    for_each = var.kms_key_id == null ? [] : [var.kms_key_id]
    content {
      default_kms_key_name = encryption.value
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_storage_managed_folder" "root" {
  for_each = local.folders

  bucket = google_storage_bucket.this[each.value.bucket].name
  name   = "${each.value.root}/"
}

resource "google_storage_managed_folder_iam_member" "root" {
  for_each = local.grants

  bucket         = google_storage_managed_folder.root[each.value.folder].bucket
  managed_folder = google_storage_managed_folder.root[each.value.folder].name
  role           = each.value.role
  member         = each.value.member
}

# Terraform's backend writes an empty state the first time it opens a root. Plan accounts
# are read-only, so without this object the first plan of every root would fail.
resource "google_storage_bucket_object" "initial_state" {
  for_each = var.roots

  bucket       = google_storage_managed_folder.root["state/${each.key}"].bucket
  name         = "${google_storage_managed_folder.root["state/${each.key}"].name}default.tfstate"
  content_type = "application/json"
  content = jsonencode({
    version           = 4
    terraform_version = "1.17.3"
    serial            = 1
    lineage           = uuidv5("url", "gs://${google_storage_bucket.this["state"].name}/${each.key}")
    outputs           = {}
    resources         = []
    check_results     = null
  })

  lifecycle {
    prevent_destroy = true

    # The pipeline owns this object from the first apply. Bootstrap must never reset it.
    ignore_changes = all
  }
}

# Interface files hold identifiers only, and later roots need to read them. Keyed by a fixed
# name per identity, so that removing one root never removes access another root still needs.
resource "google_storage_bucket_iam_member" "interface_reader" {
  for_each = var.interface_readers

  bucket = google_storage_bucket.this["interfaces"].name
  role   = "roles/storage.objectViewer"
  member = each.value
}

# The verifier reads what was deployed and adds the result of each scan. It can neither
# change nor delete a record.
resource "google_storage_bucket_iam_member" "verifier" {
  for_each = toset(["interfaces", "records"])

  bucket = google_storage_bucket.this[each.key].name
  role   = "roles/storage.objectViewer"
  member = var.verifier
}

resource "google_storage_managed_folder" "scans" {
  bucket = google_storage_bucket.this["records"].name
  name   = "scans/"
}

resource "google_storage_managed_folder_iam_member" "scans" {
  bucket         = google_storage_managed_folder.scans.bucket
  managed_folder = google_storage_managed_folder.scans.name
  role           = "roles/storage.objectCreator"
  member         = var.verifier
}
