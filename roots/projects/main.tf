# Stage 4: the projects that later stages build in, plus any the customer adds.
locals {
  customer_id = var.customer.metadata.customer_id
  settings    = var.customer.spec.projects
  security    = var.customer.spec.security

  # Keys are part of the project ID, which can never change. Four letters at most, so
  # that the longest customer ID still fits. Later stages add the APIs they need.
  # Scanning costs money for every new image, so its API stays off until it is needed.
  scan_images = local.security.vulnerability_scanning && length(local.security.image_repositories) > 0

  # One project per cluster, so that access to one says nothing about the other.
  clusters = { for environment, key in { prod = "gkep", nonprod = "gken" } : environment => key if var.customer.spec.gke.enabled && contains(var.customer.spec.gke.environments, environment) }

  cluster_projects = { for environment, key in local.clusters : key => {
    name        = environment == "prod" ? "Production cluster" : "Non-production cluster"
    folder      = environment == "prod" ? "production" : "nonproduction"
    environment = environment
    apis        = ["binaryauthorization.googleapis.com", "compute.googleapis.com", "container.googleapis.com", "gkebackup.googleapis.com", "iam.googleapis.com", "logging.googleapis.com", "monitoring.googleapis.com"]
  } }

  # Google's cluster account in a network project does the network work for the cluster.
  network_apis = { for environment in ["prod", "nonprod"] : environment => concat(["compute.googleapis.com", "dns.googleapis.com"], contains(keys(local.clusters), environment) ? ["container.googleapis.com"] : []) }

  # Away from the clusters, so that whoever damages a cluster project cannot reach its backups.
  backup_projects = length(local.clusters) == 0 ? {} : {
    bkup = { name = "Backups", folder = "security", environment = "shared", apis = ["gkebackup.googleapis.com", "monitoring.googleapis.com", "workloadidentity.googleapis.com"] }
  }

  foundation = merge(local.cluster_projects, local.backup_projects, {
    logs = { name = "Audit logging", folder = "security", environment = "shared", apis = ["logging.googleapis.com", "monitoring.googleapis.com", "storage.googleapis.com"] }
    sec  = { name = "Security operations", folder = "security", environment = "shared", apis = concat(["artifactregistry.googleapis.com", "pubsub.googleapis.com", "secretmanager.googleapis.com", "securitycenter.googleapis.com", "workloadidentity.googleapis.com"], local.scan_images ? ["containerscanning.googleapis.com"] : []) }
    fin  = { name = "Cost reporting", folder = "security", environment = "shared", apis = ["bigquery.googleapis.com", "monitoring.googleapis.com"] }
    kms  = { name = "Key management", folder = "security", environment = "shared", apis = ["cloudkms.googleapis.com"] }
    netp = { name = "Production network", folder = "networking", environment = "prod", apis = local.network_apis["prod"] }
    netn = { name = "Non-production network", folder = "networking", environment = "nonprod", apis = local.network_apis["nonprod"] }
  })

  # The role of each foundation project, as a value of the foundation-role tag. GCP uses it
  # to decide which roles the IAM pipeline may grant there. Customer projects carry none, so
  # only read-only roles can be granted in them.
  role_tags = merge(
    { for key in keys(local.cluster_projects) : key => "cluster" },
    { for key in keys(local.backup_projects) : key => "backup" },
    { logs = "logs", sec = "security", fin = "cost", kms = "kms", netp = "network", netn = "network" },
  )

  # Google creates a default compute account with every project that enables Compute. In
  # cluster and network projects, it would be a second account that the gke deployer could
  # act as, so it is switched off.
  without_default_account = merge(local.cluster_projects, { netp = {}, netn = {} })

  projects = merge(
    { for key, project in local.foundation : key => merge(project, {
      critical    = true
      existing    = null
      application = "foundation"
      cost_center = local.settings.cost_center
      owner       = local.settings.owner
    }) },
    { for key, project in local.settings.additional : key => {
      critical    = false
      existing    = project.existing_project_id
      name        = project.display_name
      folder      = project.folder
      environment = project.environment
      application = project.application
      apis        = project.apis
      cost_center = coalesce(project.cost_center, local.settings.cost_center)
      owner       = coalesce(project.owner, local.settings.owner)
    } if !contains(keys(local.foundation), key) },
  )
}

module "projects" {
  source = "../../modules/project-factory"

  billing_account_id = var.customer.spec.organization.billing_account_id
  projects = {
    for key, project in local.projects : key => {
      project_id = coalesce(project.existing, "${local.customer_id}-${key}-${local.settings.id_suffix}")
      name       = project.name
      folder_id  = var.interfaces.hierarchy.folder_ids[project.folder]
      apis       = project.apis
      critical   = project.critical
      labels = {
        customer_id = local.customer_id
        environment = project.environment
        application = project.application
        cost_center = project.cost_center
        owner       = project.owner
      }
    }
  }
}

# Existing customer projects are taken over as they are, instead of being created again.
# Their folder must already be the one in customer.yaml: this pipeline may not move projects.
import {
  for_each = { for key, project in local.settings.additional : key => project.existing_project_id if project.existing_project_id != null }
  to       = module.projects.google_project.this[each.key]
  id       = "projects/${each.value}"
}

data "google_tags_tag_key" "role" {
  parent     = "organizations/${var.customer.spec.organization.organization_id}"
  short_name = "foundation-role"
}

data "google_tags_tag_value" "role" {
  for_each = toset(values(local.role_tags))

  parent     = data.google_tags_tag_key.role.id
  short_name = each.key
}

# Set once, when the project is created. Deny rules stop every pipeline from removing it.
resource "google_tags_tag_binding" "role" {
  for_each = local.role_tags

  parent    = "//cloudresourcemanager.googleapis.com/projects/${module.projects.project_numbers[each.key]}"
  tag_value = data.google_tags_tag_value.role[each.value].id

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_project_default_service_accounts" "disabled" {
  for_each = local.without_default_account

  project        = module.projects.project_ids[each.key]
  action         = "DISABLE"
  restore_policy = "NONE"

  depends_on = [module.projects]
}

# Created here because later stages give this account access before the cluster exists.
module "node_accounts" {
  source   = "../../modules/service-accounts"
  for_each = local.clusters

  project_id = module.projects.project_ids[each.value]
  accounts   = { "gke-nodes" = { display_name = "Cluster nodes" } }
}

# Secret Manager's account appears only when asked for. Stage 6 gives it the data key, which
# encrypts every secret, so it must exist before then.
resource "google_workload_identity_service_agent" "secrets" {
  parent = "projects/${module.projects.project_numbers["sec"]}/locations/global/serviceProducers/secretmanager.googleapis.com"

  depends_on = [module.projects]
}

# Asks Google to create its backup account now. Otherwise it appears with the first backup
# plan, but that plan already needs the account to have access to the encryption key.
resource "google_workload_identity_service_agent" "backup" {
  for_each = local.backup_projects

  parent = "projects/${module.projects.project_numbers[each.key]}/locations/global/serviceProducers/gkebackup.googleapis.com"

  depends_on = [module.projects]
}
