# Stage 5: access for later deployment accounts and for the customer's groups. Roles must
# also be in baselines/grantable_roles.yaml, or both the policy check and GCP refuse them.
locals {
  folders  = { for key, id in var.interfaces.hierarchy.folder_ids : key => "folders/${id}" }
  projects = { for key, id in var.interfaces.projects.project_ids : key => "projects/${id}" }

  # Cluster environment to the keys of its cluster and network projects.
  clusters = { for environment, keys in {
    prod    = { cluster = "gkep", network = "netp" }
    nonprod = { cluster = "gken", network = "netn" }
  } : environment => keys if var.customer.spec.gke.enabled && contains(var.customer.spec.gke.environments, environment) }

  cluster_deployers = flatten([for keys in values(local.clusters) : [
    # Using service accounts is limited to this project, where only the node account exists.
    {
      function = "gke"
      scope    = local.projects[keys.cluster]
      apply    = ["roles/compute.viewer", "roles/container.clusterAdmin", "roles/iam.serviceAccountUser"]
      plan     = ["roles/compute.viewer", "roles/container.clusterViewer"]
    },
    # Which images may run is decided by another account than the one that builds clusters.
    {
      function = "security"
      scope    = local.projects[keys.cluster]
      apply    = ["roles/binaryauthorization.policyEditor"]
      plan     = ["roles/binaryauthorization.policyViewer"]
    },
  ]])

  # Nodes may write logs and metrics. Google's cluster account may use the shared network.
  cluster_grants = flatten([for keys in values(local.clusters) : [
    {
      scope  = local.projects[keys.cluster]
      role   = "roles/container.defaultNodeServiceAccount"
      member = "serviceAccount:gke-nodes@${var.interfaces.projects.project_ids[keys.cluster]}.iam.gserviceaccount.com"
    },
    {
      scope  = local.projects[keys.network]
      role   = "roles/container.hostServiceAgentUser"
      member = "serviceAccount:service-${var.interfaces.projects.project_numbers[keys.cluster]}@container-engine-robot.iam.gserviceaccount.com"
    },
  ]])

  # Google's accounts that make and restore backups. The backup project reads the clusters,
  # and each cluster reads and writes its own backups there.
  backup_agent = "serviceAccount:service-%s@gcp-sa-gkebackup.iam.gserviceaccount.com"
  backup_grants = length(local.clusters) == 0 ? [] : flatten([
    {
      scope  = local.projects["bkup"]
      role   = "roles/gkebackup.serviceAgent"
      member = format(local.backup_agent, var.interfaces.projects.project_numbers["bkup"])
    },
    [for keys in values(local.clusters) : [
      {
        scope  = local.projects[keys.cluster]
        role   = "roles/gkebackup.serviceAgent"
        member = format(local.backup_agent, var.interfaces.projects.project_numbers["bkup"])
      },
      {
        scope  = local.projects["bkup"]
        role   = "roles/gkebackup.crossProjectServiceAgent"
        member = "serviceAccount:service-${var.interfaces.projects.project_numbers[keys.cluster]}@container-engine-robot.iam.gserviceaccount.com"
      },
    ]],
  ])

  # Functions whose folders or projects do not exist yet are added with their stage.
  deployers = concat(local.cluster_deployers, [
    {
      function = "networking"
      scope    = local.folders["networking"]
      apply    = ["roles/compute.networkAdmin", "roles/compute.securityAdmin", "roles/compute.xpnAdmin", "roles/dns.admin"]
      plan     = ["roles/compute.viewer", "roles/dns.reader", "roles/iam.securityReviewer"]
    },
    # Lets customer projects in these folders join a shared network.
    {
      function = "networking"
      scope    = local.folders["production"]
      apply    = ["roles/compute.xpnAdmin"]
      plan     = ["roles/compute.viewer"]
    },
    {
      function = "networking"
      scope    = local.folders["nonproduction"]
      apply    = ["roles/compute.xpnAdmin"]
      plan     = ["roles/compute.viewer"]
    },
    {
      function = "security"
      scope    = local.projects["kms"]
      apply    = ["roles/cloudkms.admin"]
      plan     = ["roles/cloudkms.viewer", "roles/iam.securityReviewer"]
    },
    {
      function = "security"
      scope    = local.projects["logs"]
      apply    = ["roles/logging.configWriter"]
      plan     = ["roles/logging.viewer", "roles/iam.securityReviewer"]
    },
    {
      function = "security"
      scope    = local.projects["sec"]
      apply    = ["roles/artifactregistry.admin", "roles/pubsub.admin", "roles/secretmanager.admin"]
      plan     = ["roles/artifactregistry.reader", "roles/iam.securityReviewer", "roles/pubsub.viewer", "roles/secretmanager.viewer"]
    },
    {
      function = "observability"
      scope    = local.projects["logs"]
      apply    = ["roles/monitoring.editor"]
      plan     = ["roles/monitoring.viewer"]
    },
    # Budgets belong to the billing account, where only the customer can grant access.
    {
      function = "finops"
      scope    = local.projects["fin"]
      apply    = ["roles/bigquery.user", "roles/monitoring.notificationChannelEditor"]
      plan     = ["roles/bigquery.metadataViewer", "roles/monitoring.notificationChannelViewer"]
    },
  ])

  people = {
    auditors = concat(
      [for key in ["security", "networking", "production", "nonproduction", "sandbox"] : { scope = local.folders[key], role = "roles/iam.securityReviewer" }],
      [{ scope = local.projects["logs"], role = "roles/logging.privateLogViewer" }],
    )
    cluster_admins = [
      for keys in values(local.clusters) : { scope = local.projects[keys.cluster], role = "roles/container.admin" }
    ]
    cost_viewers = [
      for role in ["roles/bigquery.dataViewer", "roles/bigquery.jobUser"] : { scope = local.projects["fin"], role = role }
    ]
    network_admins = [
      { scope = local.folders["networking"], role = "roles/compute.viewer" },
    ]
    observability_admins = [
      { scope = local.projects["logs"], role = "roles/monitoring.editor" },
    ]
    platform_engineers = [
      for role in ["roles/compute.viewer", "roles/logging.viewer", "roles/monitoring.viewer"] : { scope = local.folders["nonproduction"], role = role }
    ]
    # Restoring can overwrite a cluster and reveal its secrets, so this group is as powerful
    # as the cluster administrators.
    recovery_admins = length(local.clusters) == 0 ? [] : concat(
      [{ scope = local.projects["bkup"], role = "roles/gkebackup.viewer" }],
      [for keys in values(local.clusters) : { scope = local.projects[keys.cluster], role = "roles/gkebackup.restoreAdmin" }],
    )
    security_admins = [
      { scope = local.folders["security"], role = "roles/iam.securityReviewer" },
      { scope = local.projects["logs"], role = "roles/logging.privateLogViewer" },
    ]
  }

  # Google's own account that copies audit logs into the log project in the next stage. Its
  # name comes from Google, and reading it makes Google create the account if it is missing.
  log_writer_grants = [
    for role in ["roles/logging.bucketWriter", "roles/logging.logWriter"] : {
      scope  = local.projects["logs"]
      role   = role
      member = "serviceAccount:${data.google_logging_organization_settings.this.logging_service_account_id}"
    }
  ]

  deployer_grants = flatten([
    for item in local.deployers : [
      for kind in ["apply", "plan"] : [
        for role in item[kind] : {
          scope  = item.scope
          role   = role
          member = "serviceAccount:tf-${kind}-${item.function}@${var.identity_project_id}.iam.gserviceaccount.com"
        }
      ]
    ]
  ])

  people_grants = flatten([
    for name, email in var.customer.spec.access.groups : [
      for grant in local.people[name] : merge(grant, { member = "group:${email}" })
    ] if email != null
  ])
}

data "google_logging_organization_settings" "this" {
  organization = var.customer.spec.organization.organization_id
}

module "grants" {
  source = "../../modules/iam-bindings"

  # One group may fill two functions, so the same grant can appear twice.
  grants = {
    for grant in distinct(concat(local.deployer_grants, local.cluster_grants, local.backup_grants, local.log_writer_grants, local.people_grants)) :
    "${grant.scope} ${grant.role} ${grant.member}" => grant
  }
}
