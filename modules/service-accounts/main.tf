# This module deliberately has no way to create a service account key.

locals {
  impersonation = merge([
    for id, account in var.accounts : {
      for name, member in account.impersonators : "${id} ${name}" => { account = id, member = member }
    }
  ]...)
}

resource "google_service_account" "this" {
  for_each = var.accounts

  project      = var.project_id
  account_id   = each.key
  display_name = each.value.display_name

  # Deleting an account removes every grant made to it, and a new account with the same
  # name is a different principal. A renamed key must never do that silently.
  lifecycle {
    prevent_destroy = true
  }
}

resource "google_service_account_iam_member" "federated" {
  for_each = local.impersonation

  service_account_id = google_service_account.this[each.value.account].name
  role               = "roles/iam.workloadIdentityUser"
  member             = each.value.member
}
