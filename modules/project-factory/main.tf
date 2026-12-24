locals {
  apis = merge([
    for key, project in var.projects : { for api in project.apis : "${key} ${api}" => { project = key, api = api } }
  ]...)
}

resource "google_project" "this" {
  #checkov:skip=CKV2_GCP_5:Needs access rights this deployer is denied. The audit stage sets it for the whole organization.
  for_each = var.projects

  name                = each.value.name
  project_id          = each.value.project_id
  folder_id           = each.value.folder_id
  billing_account     = var.billing_account_id
  labels              = each.value.labels
  auto_create_network = false
  deletion_policy     = "PREVENT"

  lifecycle {
    prevent_destroy = true
  }
}

# Stops everyone, administrators included, until the lien itself is removed.
resource "google_resource_manager_lien" "this" {
  for_each = { for key, project in var.projects : key => project if project.critical }

  parent       = "projects/${google_project.this[each.key].number}"
  restrictions = ["resourcemanager.projects.delete"]
  origin       = "gcp-enterprise-foundation"
  reason       = "Other parts of the foundation depend on this project."
}

# Removing an API from the list stops managing it but leaves it on, so that nothing
# still using it breaks.
resource "google_project_service" "this" {
  for_each = local.apis

  project            = google_project.this[each.value.project].project_id
  service            = each.value.api
  disable_on_destroy = false
}
