# Stage 11, shared by the production and non-production roots. Each has its own project,
# state, plan and approval, so a mistake in one cannot reach the other.
locals {
  spec        = var.customer.spec
  environment = local.spec.network.environments[var.environment]
  project_id  = var.interfaces.projects.project_ids[{ prod = "gkep", nonprod = "gken" }[var.environment]]

  # Created with the project, before the cluster, so that access could be prepared.
  node_account = "gke-nodes@${local.project_id}.iam.gserviceaccount.com"

  # Connected networks may use public addresses inside. Google treats those as internet.
  private_range = "^(10[.]|172[.](1[6-9]|2[0-9]|3[01])[.]|192[.]168[.]|100[.](6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])[.])"
  admin_ranges  = [for range in concat(local.environment.cidrs, local.spec.network.connected_external_cidrs) : range if can(regex(local.private_range, range))]

  labels = {
    customer_id = var.customer.metadata.customer_id
    environment = var.environment
    application = "foundation"
    cost_center = local.spec.projects.cost_center
    owner       = local.spec.projects.owner
  }
}

module "cluster" {
  source = "../../../modules/gke/cluster"

  project_id           = local.project_id
  name                 = var.environment
  location             = local.spec.gke.location
  network_id           = var.network.network_id
  subnet_id            = var.network.subnets["gke"].id
  pods_range_name      = "pods"
  services_range_name  = "services"
  admin_access         = local.spec.gke.admin_access
  admin_ranges         = local.admin_ranges
  secrets_key_id       = var.interfaces["audit-kms"].key_ids["gke"]
  node_service_account = local.node_account
  release_channel      = local.spec.gke.release_channel
  maintenance_window   = local.spec.gke.maintenance_window
  labels               = local.labels
}

module "node_pools" {
  source   = "../../../modules/gke/node-pool"
  for_each = local.spec.gke.node_pools

  project_id      = local.project_id
  location        = local.spec.gke.location
  cluster_name    = module.cluster.name
  name            = each.key
  machine_type    = each.value.machine_type
  min_nodes       = each.value.min_nodes
  max_nodes       = each.value.max_nodes
  disk_size_gb    = each.value.disk_size_gb
  service_account = local.node_account
  labels          = local.labels
}
