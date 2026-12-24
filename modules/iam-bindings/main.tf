# Adds single grants and leaves every other grant alone. Taking over a whole policy could
# erase access that Google or the customer manages.
resource "google_folder_iam_member" "this" {
  for_each = { for key, grant in var.grants : key => grant if startswith(grant.scope, "folders/") }

  folder = each.value.scope
  role   = each.value.role
  member = each.value.member
}

resource "google_project_iam_member" "this" {
  for_each = { for key, grant in var.grants : key => grant if startswith(grant.scope, "projects/") }

  project = trimprefix(each.value.scope, "projects/")
  role    = each.value.role
  member  = each.value.member
}
