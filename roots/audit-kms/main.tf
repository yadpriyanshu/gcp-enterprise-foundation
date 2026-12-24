# Stage 6: one protected copy of every audit log, and the keys that later stages encrypt with.
locals {
  organization_id = var.customer.spec.organization.organization_id
  region          = var.customer.spec.regions.primary

  # Google's own accounts that encrypt Kubernetes secrets for each cluster.
  cluster_accounts = [
    for environment, key in { prod = "gkep", nonprod = "gken" } :
    "serviceAccount:service-${var.interfaces.projects.project_numbers[key]}@container-engine-robot.iam.gserviceaccount.com"
    if var.customer.spec.gke.enabled && contains(var.customer.spec.gke.environments, environment)
  ]
}

module "audit_logs" {
  source = "../../modules/observability/log-sinks"

  organization_id = local.organization_id
  project_id      = var.interfaces.projects.project_ids["logs"]
  location        = local.region
  name            = "audit"
  description     = "Audit logs of the whole organization. Managed by Terraform."
  filter          = "logName:\"/logs/cloudaudit.googleapis.com%2F\""
  retention_days  = var.customer.spec.audit_logs.retention_days
  locked          = var.customer.spec.audit_logs.lock_retention

  # The iam root gave this account access to the log project.
  writer_identity = "serviceAccount:service-org-${local.organization_id}@gcp-sa-logging.iam.gserviceaccount.com"
}

locals {
  # Google's accounts that encrypt backups: one stores the volumes, the others describe
  # what runs in each cluster.
  backup_accounts = length(local.cluster_accounts) == 0 ? [] : concat(local.cluster_accounts, [
    "serviceAccount:service-${var.interfaces.projects.project_numbers["bkup"]}@gcp-sa-gkebackup.iam.gserviceaccount.com",
  ])
  backup_region = var.customer.spec.backup.cross_region ? var.customer.spec.backup.location : local.region

  labels = {
    customer_id = var.customer.metadata.customer_id
    environment = "shared"
    application = "foundation"
    cost_center = var.customer.spec.projects.cost_center
    owner       = var.customer.spec.projects.owner
  }
}

module "keys" {
  source = "../../modules/security/kms"

  project_id = var.interfaces.projects.project_ids["kms"]
  name       = "foundation"
  location   = local.region

  # One key per purpose, so that losing or revoking one does not affect the others. Each
  # service gets access only to its own key.
  keys = ["backup", "data", "gke"]

  # Access to the backup key stays here even when backups go elsewhere. Otherwise asking for
  # another region later would cut off existing backups before the move is refused.
  users = {
    gke    = local.cluster_accounts
    backup = local.backup_accounts
    # Secret Manager encrypts every secret value with this key.
    data = ["serviceAccount:service-${var.interfaces.projects.project_numbers["sec"]}@gcp-sa-secretmanager.iam.gserviceaccount.com"]
  }
  labels = local.labels
}

# Backups must be encrypted in their own region. Otherwise losing the primary region would
# make the copies elsewhere unreadable.
module "backup_keys" {
  source = "../../modules/security/kms"
  count  = local.backup_region != local.region && length(local.cluster_accounts) > 0 ? 1 : 0

  project_id = var.interfaces.projects.project_ids["kms"]
  name       = "foundation"
  location   = local.backup_region
  keys       = ["backup"]
  users      = { backup = local.backup_accounts }
  labels     = local.labels
}
