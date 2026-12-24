# Stage 8: publishing of security findings, and central places for secrets and container images.
locals {
  spec       = var.customer.spec
  security   = local.spec.security
  project_id = var.interfaces.projects.project_ids["sec"]
  region     = local.spec.regions.primary

  labels = {
    customer_id = var.customer.metadata.customer_id
    environment = "shared"
    application = "foundation"
    cost_center = local.spec.projects.cost_center
    owner       = local.spec.projects.owner
  }

  clusters = {
    for environment, key in { prod = "gkep", nonprod = "gken" } : key => var.interfaces.projects.project_ids[key]
    if local.spec.gke.enabled && contains(local.spec.gke.environments, environment)
  }

  # Service accounts are named by project key and account name, so they always belong to
  # one of the customer's own projects.
  members = { for user in distinct(flatten([
    [for secret in values(local.security.secrets) : secret.readers],
    [for repository in values(local.security.image_repositories) : concat(repository.readers, repository.writers)],
  ])) : "${user.project} ${user.account}" => "serviceAccount:${user.account}@${var.interfaces.projects.project_ids[user.project]}.iam.gserviceaccount.com" }
}

module "findings" {
  source = "../../modules/security/scc"
  count  = local.security.scc_tier == "none" ? 0 : 1

  organization_id = local.spec.organization.organization_id
  project_id      = local.project_id
  name            = "security-findings"
  regions         = [local.region]
  labels          = local.labels
}

module "secrets" {
  source = "../../modules/security/secret-manager"

  project_id     = local.project_id
  location       = local.region
  kms_key_id     = var.interfaces["audit-kms"].key_ids["data"]
  value_managers = [for email in compact([local.spec.access.groups.security_admins]) : "group:${email}"]
  labels         = local.labels
  secrets = { for name, secret in local.security.secrets : name => {
    readers = [for user in secret.readers : local.members["${user.project} ${user.account}"]]
  } }
}

module "images" {
  source = "../../modules/security/supply-chain"

  project_id             = local.project_id
  location               = local.region
  vulnerability_scanning = local.security.vulnerability_scanning
  cluster_projects       = local.clusters
  allowed_images         = local.spec.gke.allowed_images
  labels                 = local.labels
  repositories = { for name, repository in local.security.image_repositories : name => {
    readers = concat(
      [for user in repository.readers : local.members["${user.project} ${user.account}"]],
      [for project_id in values(local.clusters) : "serviceAccount:gke-nodes@${project_id}.iam.gserviceaccount.com"],
    )
    writers = [for user in repository.writers : local.members["${user.project} ${user.account}"]]
  } }
}
