resource "google_artifact_registry_repository" "this" {
  #checkov:skip=CKV_GCP_84:Google-managed keys encrypt it. Customer keys come with the first service that needs them.
  for_each = var.repositories

  project         = var.project_id
  location        = var.location
  repository_id   = each.key
  description     = "Container images. Managed by Terraform."
  format          = "DOCKER"
  mode            = "STANDARD_REPOSITORY"
  labels          = var.labels
  deletion_policy = "PREVENT"

  # A tag always means the same image, so what was reviewed is what runs.
  docker_config {
    immutable_tags = true
  }

  vulnerability_scanning_config {
    enablement_config = var.vulnerability_scanning ? "INHERITED" : "DISABLED"
  }

  # Storage grows with every build otherwise. Tagged images are never removed, so whatever
  # a cluster runs by tag stays available.
  cleanup_policy_dry_run = false
  cleanup_policies {
    id     = "delete-old-untagged"
    action = "DELETE"
    condition {
      tag_state  = "UNTAGGED"
      older_than = "2592000s" # 30 days
    }
  }
  cleanup_policies {
    id     = "keep-newest"
    action = "KEEP"
    most_recent_versions {
      keep_count = 20
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_artifact_registry_repository_iam_member" "this" {
  for_each = merge(flatten([
    for name, repository in var.repositories : [
      for role, members in { reader = repository.readers, writer = repository.writers } : {
        for member in members : "${name} ${role} ${member}" => { repository = name, role = role, member = member }
      }
    ]
  ])...)

  project    = var.project_id
  location   = var.location
  repository = google_artifact_registry_repository.this[each.value.repository].repository_id
  role       = "roles/artifactregistry.${each.value.role}"
  member     = each.value.member
}

# Decides which images clusters in a project may start. Google's own system images are always
# allowed, because clusters cannot work without them.
resource "google_binary_authorization_policy" "this" {
  for_each = var.cluster_projects

  project                       = each.value
  description                   = "Only listed image sources may run. Managed by Terraform."
  global_policy_evaluation_mode = "ENABLE"

  default_admission_rule {
    evaluation_mode  = "ALWAYS_DENY"
    enforcement_mode = "ENFORCED_BLOCK_AND_AUDIT_LOG"
  }

  dynamic "admission_whitelist_patterns" {
    for_each = concat(
      [for name in sort(keys(var.repositories)) : "${var.location}-docker.pkg.dev/${var.project_id}/${name}/**"],
      sort(var.allowed_images),
    )
    content {
      name_pattern = admission_whitelist_patterns.value
    }
  }

  # Removing the policy would let every image run.
  deletion_policy = "PREVENT"
  lifecycle {
    prevent_destroy = true
  }
}
