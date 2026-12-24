# Stage 7, shared by the production and non-production roots. Each has its own state, and
# nothing here connects one network to the other.
locals {
  spec        = var.customer.spec
  network     = local.spec.network
  environment = local.network.environments[var.environment]
  project_id  = var.interfaces.projects.project_ids[{ prod = "netp", nonprod = "netn" }[var.environment]]

  subnets = { for name, subnet in local.environment.subnets : name => {
    region           = coalesce(subnet.region, local.spec.regions.primary)
    range            = subnet.range
    secondary_ranges = subnet.secondary_ranges
  } }

  # Google publishes these fixed addresses for private access to its APIs.
  google_api_ranges    = ["199.36.153.8/30", "34.126.0.0/18"]
  google_api_addresses = ["199.36.153.8", "199.36.153.9", "199.36.153.10", "199.36.153.11"]

  cluster_key = { prod = "gkep", nonprod = "gken" }[var.environment]
  has_cluster = local.spec.gke.enabled && contains(local.spec.gke.environments, var.environment)

  service_projects = merge(local.has_cluster ? { (local.cluster_key) = {
    project_id     = var.interfaces.projects.project_ids[local.cluster_key]
    project_number = var.interfaces.projects.project_numbers[local.cluster_key]
    subnets        = ["gke"]
    clusters       = true
    } } : {}, {
    for key, project in local.spec.projects.additional : key => {
      project_id     = var.interfaces.projects.project_ids[key]
      project_number = var.interfaces.projects.project_numbers[key]
      subnets        = project.subnets
      clusters       = false
    } if project.environment == var.environment && length(project.subnets) > 0
  })
}

module "vpc" {
  source = "../../../modules/networking/vpc"

  project_id        = local.project_id
  name              = var.environment
  description       = "Shared ${var.environment} network. Managed by Terraform."
  subnets           = local.subnets
  flow_log_sampling = local.network.flow_log_sampling
  google_api_ranges = local.google_api_ranges
  internet_route    = local.network.nat_enabled
}

module "firewall" {
  source = "../../../modules/networking/firewall"

  project_id        = local.project_id
  name              = var.environment
  network_id        = module.vpc.network_id
  internal_ranges   = concat(local.environment.cidrs, local.network.connected_external_cidrs)
  google_api_ranges = local.google_api_ranges
  internet_https    = local.network.nat_enabled
  rules             = local.environment.firewall_rules
  # Empty unless the customer lists domains, in which case only those can be reached.
  internet_https_domains = local.network.egress_domains
  cluster_ranges         = local.has_cluster ? concat([local.subnets["gke"].range], values(local.subnets["gke"].secondary_ranges)) : []
}

module "dns" {
  source = "../../../modules/networking/dns"

  project_id = local.project_id
  name       = var.environment
  network_id = module.vpc.network_id
  google_api_domains = {
    "gcr.io"         = "gcr.io"
    "googleapis.com" = "private.googleapis.com"
    "pkg.dev"        = "pkg.dev"
  }
  google_api_addresses = local.google_api_addresses
  labels = {
    customer_id = var.customer.metadata.customer_id
    environment = var.environment
    application = "foundation"
    cost_center = local.spec.projects.cost_center
    owner       = local.spec.projects.owner
  }
}

# Machines get a way out, and projects get the network, only once the firewall is in place.
module "nat" {
  source = "../../../modules/networking/nat"

  project_id = local.project_id
  network_id = module.vpc.network_id
  regions    = local.network.nat_enabled ? toset([for subnet in values(local.subnets) : subnet.region]) : []

  depends_on = [module.firewall]
}

module "shared_vpc" {
  source = "../../../modules/networking/shared-vpc"

  host_project_id  = local.project_id
  subnet_regions   = { for name, subnet in module.vpc.subnets : name => subnet.region }
  service_projects = local.service_projects

  depends_on = [module.firewall]
}
