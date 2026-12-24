locals {
  # The exact reusable workflows that may authenticate, at the framework releases the customer
  # approved. A prefix would also accept unreviewed branches, new files and commits that exist
  # only in a fork of the framework repository.
  workflow_refs = sort(flatten([
    for file in var.workflows : [
      for ref in var.framework_refs : "${var.framework_repository}/.github/workflows/${file}@${ref}"
    ]
  ]))

  # Every part must hold. GitHub uses one token issuer for all tenants, so without the
  # numeric IDs any GitHub repository could authenticate. A token with no environment
  # claim fails to evaluate and is rejected.
  condition = join(" && ", [
    "assertion.repository_id == '${var.github_repository_id}'",
    "assertion.repository_owner_id == '${var.github_owner_id}'",
    "assertion.ref == 'refs/heads/${var.branch}'",
    "assertion.runner_environment == 'github-hosted'",
    "assertion.job_workflow_ref in [${join(", ", [for ref in local.workflow_refs : "'${ref}'"])}]",
    "assertion.environment in [${join(", ", [for name in sort(var.environments) : "'${name}'"])}]",
  ])
}

resource "google_iam_workload_identity_pool" "this" {
  project                   = var.project_id
  workload_identity_pool_id = var.pool_id
  display_name              = "GitHub Actions"

  lifecycle {
    prevent_destroy = true
  }
}

# One provider per pool, so subjects from different issuers cannot collide.
resource "google_iam_workload_identity_pool_provider" "github" {
  #checkov:skip=CKV_GCP_125:The check accepts only the name-based sub claim. Numeric IDs are stricter.
  project                            = var.project_id
  workload_identity_pool_id          = google_iam_workload_identity_pool.this.workload_identity_pool_id
  workload_identity_pool_provider_id = "github"
  display_name                       = "GitHub"
  attribute_condition                = local.condition

  # Only the environment grants access. The others are mapped so that audit logs of every
  # token exchange show which workflow, commit and run asked for it.
  attribute_mapping = {
    "google.subject"         = "assertion.sub"
    "attribute.environment"  = "assertion.environment"
    "attribute.workflow_sha" = "assertion.job_workflow_sha"
    "attribute.run_id"       = "assertion.run_id"
    "attribute.actor_id"     = "assertion.actor_id"
  }

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }

  lifecycle {
    prevent_destroy = true
  }
}
