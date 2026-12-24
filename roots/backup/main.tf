# Stage 12: backups of every cluster, kept in a project of their own.
locals {
  spec     = var.customer.spec
  settings = local.spec.backup

  # How much work may be lost, in minutes. foundationctl holds the same targets.
  targets = { STANDARD = 1440, BUSINESS = 240, CRITICAL = 60 }

  # Profiles that a business depends on keep their backups out of everyone's reach.
  locked = contains(["BUSINESS", "CRITICAL"], local.settings.profile)

  cluster_keys = { prod = "gkep", nonprod = "gken" }
}

module "clusters" {
  source   = "../../modules/backup-dr/gke"
  for_each = toset(local.spec.gke.environments)

  cluster_id     = var.interfaces["gke/${each.key}"].cluster_id
  project_id     = var.interfaces["projects"].project_ids["bkup"]
  project_number = var.interfaces["projects"].project_numbers["bkup"]
  # The cluster's project, the only place its backups may be restored to.
  cluster_project_number = var.interfaces["projects"].project_numbers[local.cluster_keys[each.key]]
  lock_retention         = local.locked
  name                   = each.key
  location               = local.settings.cross_region ? local.settings.location : local.spec.regions.primary
  key_id                 = var.interfaces["audit-kms"].key_ids["backup"]
  target_rpo_minutes     = local.targets[local.settings.profile]
  retention_days         = local.settings.retention_days
  delete_lock_days       = local.settings.delete_lock_days

  labels = {
    customer_id = var.customer.metadata.customer_id
    environment = each.key
    application = "foundation"
    cost_center = local.spec.projects.cost_center
    owner       = local.spec.projects.owner
  }
}
