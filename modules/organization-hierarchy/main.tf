# Two levels, because a folder cannot refer to another instance of the same resource.
# Deeper trees are possible in GCP but make inherited access hard to review.

locals {
  top    = { for key, folder in var.folders : key => folder if folder.parent == null }
  nested = { for key, folder in var.folders : key => folder if folder.parent != null }
}

resource "google_folder" "top" {
  for_each = local.top

  display_name        = each.value.display_name
  parent              = "organizations/${var.organization_id}"
  deletion_protection = true

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_folder" "nested" {
  for_each = local.nested

  display_name        = each.value.display_name
  parent              = google_folder.top[each.value.parent].name
  deletion_protection = true

  lifecycle {
    prevent_destroy = true
  }
}
