# Run once by a customer administrator. See README.md.

locals {
  labels = {
    customer_id = var.customer_id
    environment = "bootstrap"
    application = "foundation"
    cost_center = var.cost_center
    owner       = var.owner
  }

  # Organization policy has its own function, so that the account that builds folders and
  # projects can never also lift the rules that limit them.
  functions = toset(["organization", "orgpolicy", "iam", "security", "networking", "observability", "finops", "gke", "backup"])

  # One GitHub environment per function and phase. A plan job can therefore only reach the
  # read-only account of its own function, and the scan has an environment of its own.
  environments = concat(["scan"], flatten([for function in sort(local.functions) : ["plan-${function}", "apply-${function}"]]))

  # Terraform root to the deployment function that owns it.
  roots = {
    "hierarchy"          = "organization"
    "org-policy"         = "orgpolicy"
    "projects"           = "organization"
    "iam"                = "iam"
    "audit-kms"          = "security"
    "security"           = "security"
    "networking/prod"    = "networking"
    "networking/nonprod" = "networking"
    "monitoring"         = "observability"
    "finops"             = "finops"
    "gke/prod"           = "gke"
    "gke/nonprod"        = "gke"
    "backup"             = "backup"
  }

  projects = {
    state = {
      name = "Terraform state"
      apis = ["cloudresourcemanager.googleapis.com", "storage.googleapis.com"]
    }
    # For many services GCP checks the API in the project of the calling account, which is
    # this one, as well as in the project being changed.
    identity = {
      name = "CICD identity"
      apis = [
        "artifactregistry.googleapis.com",
        "bigquery.googleapis.com",
        "binaryauthorization.googleapis.com",
        "billingbudgets.googleapis.com",
        "cloudasset.googleapis.com",
        "cloudbilling.googleapis.com",
        "cloudkms.googleapis.com",
        "cloudresourcemanager.googleapis.com",
        "container.googleapis.com",
        "dns.googleapis.com",
        "gkebackup.googleapis.com",
        "iam.googleapis.com",
        "iamcredentials.googleapis.com",
        "logging.googleapis.com",
        "monitoring.googleapis.com",
        "orgpolicy.googleapis.com",
        "pubsub.googleapis.com",
        "secretmanager.googleapis.com",
        "securitycenter.googleapis.com",
        "serviceusage.googleapis.com",
        "sts.googleapis.com",
        "workloadidentity.googleapis.com",
      ]
    }
  }

  project_apis = merge([
    for key, project in local.projects : { for api in project.apis : "${key} ${api}" => { project = key, api = api } }
  ]...)

  grantable_roles = yamldecode(file("${path.module}/../baselines/grantable_roles.yaml")).grantable_roles

  # Each foundation project carries one value of this tag from the moment it is created. GCP
  # then limits each list of grantable roles to the projects with the matching value, instead
  # of letting every list apply to every project.
  role_tag = "foundation-role"
  tagged_lists = {
    kms_project      = "kms"
    logs_project     = "logs"
    security_project = "security"
    cost_project     = "cost"
    cluster_project  = "cluster"
    network_project  = "network"
    backup_project   = "backup"
  }
  grant_scopes = merge(
    {
      folders  = "resource.type == 'cloudresourcemanager.googleapis.com/Folder'"
      projects = "resource.type == 'cloudresourcemanager.googleapis.com/Project'"
    },
    { for list, value in local.tagged_lists : list => "resource.matchTag('${var.organization_id}/${local.role_tag}', '${value}')" },
  )

  # Organization access that uses Google's own roles. The iam root grants access to folders
  # and projects later.
  organization_grants = {
    "organization folder creator"     = { account = "tf-apply-organization", role = "roles/resourcemanager.folderCreator" }
    "organization folder editor"      = { account = "tf-apply-organization", role = "roles/resourcemanager.folderEditor" }
    "organization project creator"    = { account = "tf-apply-organization", role = "roles/resourcemanager.projectCreator" }
    "organization tag viewer"         = { account = "tf-apply-organization", role = "roles/resourcemanager.tagViewer" }
    "organization plan folder viewer" = { account = "tf-plan-organization", role = "roles/resourcemanager.folderViewer" }
    "organization plan tag viewer"    = { account = "tf-plan-organization", role = "roles/resourcemanager.tagViewer" }
    "orgpolicy policy admin"          = { account = "tf-apply-orgpolicy", role = "roles/orgpolicy.policyAdmin" }
    "orgpolicy plan policy viewer"    = { account = "tf-plan-orgpolicy", role = "roles/orgpolicy.policyViewer" }
    "iam plan reviewer"               = { account = "tf-plan-iam", role = "roles/iam.securityReviewer" }
  }

  deployer_principals = {
    for name, email in module.service_accounts.emails : name => "principal://iam.googleapis.com/projects/-/serviceAccounts/${email}"
  }
}

resource "google_folder" "bootstrap" {
  display_name        = "Bootstrap"
  parent              = "organizations/${var.organization_id}"
  deletion_protection = true

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_project" "this" {
  for_each = local.projects

  name                = each.value.name
  project_id          = "${var.customer_id}-${substr(each.key, 0, 4)}-${var.project_suffix}"
  folder_id           = google_folder.bootstrap.folder_id
  billing_account     = var.billing_account_id
  labels              = local.labels
  auto_create_network = false
  deletion_policy     = "PREVENT"

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_resource_manager_lien" "this" {
  for_each = local.projects

  parent       = "projects/${google_project.this[each.key].number}"
  restrictions = ["resourcemanager.projects.delete"]
  origin       = "gcp-enterprise-foundation-bootstrap"
  reason       = "Deleting this project would remove Terraform state or deployment access."

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_project_service" "this" {
  for_each = local.project_apis

  project            = google_project.this[each.value.project].project_id
  service            = each.value.api
  disable_on_destroy = false
}

# Reads of state, token exchanges and impersonation appear only in Data Access logs.
resource "google_project_iam_audit_config" "this" {
  for_each = local.projects

  project = google_project.this[each.key].project_id
  service = "allServices"

  audit_log_config {
    log_type = "ADMIN_READ"
  }
  audit_log_config {
    log_type = "DATA_READ"
  }
  audit_log_config {
    log_type = "DATA_WRITE"
  }

  lifecycle {
    prevent_destroy = true
  }
}

# Records reads of configuration everywhere, and every use of identities, keys and secrets.
# Projects can add to this but cannot switch it off. Reads of ordinary data are left out,
# because their volume could be expensive.
resource "google_organization_iam_audit_config" "this" {
  for_each = {
    "allServices"                  = ["ADMIN_READ"]
    "cloudkms.googleapis.com"      = ["DATA_READ", "DATA_WRITE"]
    "iam.googleapis.com"           = ["DATA_READ", "DATA_WRITE"]
    "secretmanager.googleapis.com" = ["DATA_READ", "DATA_WRITE"]
    "sts.googleapis.com"           = ["DATA_READ", "DATA_WRITE"]
  }

  org_id  = var.organization_id
  service = each.key

  dynamic "audit_log_config" {
    for_each = each.value
    content {
      log_type = audit_log_config.value
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

# New log buckets, including the _Default bucket of every new project, stay in the customer's
# region instead of global. Only this administrator run may change it: no pipeline can.
resource "google_logging_organization_settings" "this" {
  organization         = var.organization_id
  storage_location     = var.region
  disable_default_sink = false

  lifecycle {
    prevent_destroy = true
  }
}

# The value that names the role of each foundation project. Deny rules below stop every
# pipeline from changing the tag, its values or its bindings, except that the organization
# deployer may attach a value to a project it creates.
resource "google_tags_tag_key" "role" {
  parent      = "organizations/${var.organization_id}"
  short_name  = local.role_tag
  description = "Role of a foundation project. Limits which roles the IAM pipeline can grant there."

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_tags_tag_value" "role" {
  for_each = toset(values(local.tagged_lists))

  parent      = google_tags_tag_key.role.id
  short_name  = each.key
  description = "Foundation ${each.key} project."

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_tags_tag_key_iam_member" "organization_deployer" {
  tag_key = google_tags_tag_key.role.name
  role    = "roles/resourcemanager.tagUser"
  member  = module.service_accounts.members["tf-apply-organization"]
}

module "federation" {
  source = "../modules/workload-identity-federation"

  project_id           = google_project.this["identity"].project_id
  project_number       = google_project.this["identity"].number
  github_repository_id = var.github_repository_id
  github_owner_id      = var.github_owner_id
  framework_repository = var.framework_repository
  framework_refs       = var.framework_refs
  environments         = local.environments

  depends_on = [google_project_service.this]
}

module "service_accounts" {
  source = "../modules/service-accounts"

  project_id = google_project.this["identity"].project_id
  accounts = merge(
    { "tf-verifier" = { display_name = "Read-only verifier", impersonators = { github = module.federation.environment_principals["scan"] } } },
    { for function in local.functions : "tf-plan-${function}" => {
      display_name  = "Plan ${function}"
      impersonators = { github = module.federation.environment_principals["plan-${function}"] }
    } },
    { for function in local.functions : "tf-apply-${function}" => {
      display_name  = "Apply ${function}"
      impersonators = { github = module.federation.environment_principals["apply-${function}"] }
    } },
  )
}

module "state_backend" {
  source = "../modules/state-backend"

  project_id            = google_project.this["state"].project_id
  location              = var.region
  secondary_location    = var.secondary_region
  lock_record_retention = var.lock_retention
  labels                = local.labels
  verifier              = module.service_accounts.members["tf-verifier"]
  interface_readers = merge([for function in local.functions : {
    "${function} plan"  = module.service_accounts.members["tf-plan-${function}"]
    "${function} apply" = module.service_accounts.members["tf-apply-${function}"]
  }]...)
  roots = {
    for root, function in local.roots : root => {
      plan_member  = module.service_accounts.members["tf-plan-${function}"]
      apply_member = module.service_accounts.members["tf-apply-${function}"]
    }
  }

  depends_on = [google_project_service.this]
}

# Lets the organization deployer look after projects without being their Owner.
resource "google_organization_iam_custom_role" "project" {
  for_each = {
    deployer = [
      "compute.networks.get",
      "iam.serviceAccounts.create",
      "iam.serviceAccounts.get",
      "resourcemanager.projects.createBillingAssignment",
      "resourcemanager.projects.createTagBinding",
      "resourcemanager.projects.get",
      "resourcemanager.projects.listTagBindings",
      "resourcemanager.projects.update",
      "resourcemanager.projects.updateLiens",
      "serviceusage.effectivepolicy.get",
      "serviceusage.services.enable",
      "serviceusage.services.get",
      "serviceusage.services.list",
      # Asks Google to create its own accounts early, so that later stages can grant access.
      "workloadidentity.operations.get",
      "workloadidentity.serviceAgents.create",
    ]
    reader = [
      "iam.serviceAccounts.get",
      "resourcemanager.projects.get",
      "resourcemanager.projects.listTagBindings",
      "serviceusage.services.get",
      "serviceusage.services.list",
    ]
  }

  org_id      = var.organization_id
  role_id     = "foundationProject${title(each.key)}"
  title       = "Foundation project ${each.key}"
  description = "Used only by the organization pipeline."
  permissions = each.value
  # Deleting a custom role removes every grant of it, and its ID cannot be reused for 37 days.
  lifecycle {
    prevent_destroy = true
  }
}

resource "google_organization_iam_member" "deployer" {
  for_each = local.organization_grants

  org_id = var.organization_id
  role   = each.value.role
  member = module.service_accounts.members[each.value.account]
}

# Separate from the grants above, and with the role name written out, so that scanners and
# the policy check can still read every role before apply.
resource "google_organization_iam_member" "project_role" {
  for_each = {
    deployer = "tf-apply-organization"
    reader   = "tf-plan-organization"
  }

  org_id = var.organization_id
  role   = "organizations/${var.organization_id}/roles/foundationProject${title(each.key)}"
  member = module.service_accounts.members[each.value]

  depends_on = [google_organization_iam_custom_role.project]
}

# Collecting audit logs needs a sink on the organization. Google's own role for that could
# also change every log bucket and exclusion, so these roles cover sinks only.
resource "google_organization_iam_custom_role" "log_sink" {
  for_each = {
    deployer = ["logging.sinks.create", "logging.sinks.get", "logging.sinks.list", "logging.sinks.update"]
    reader   = ["logging.sinks.get", "logging.sinks.list"]
  }

  org_id      = var.organization_id
  role_id     = "foundationLogSink${title(each.key)}"
  title       = "Foundation log sink ${each.key}"
  description = "Used only by the security pipeline."
  permissions = each.value
  # Deleting a custom role removes every grant of it, and its ID cannot be reused for 37 days.
  lifecycle {
    prevent_destroy = true
  }
}

resource "google_organization_iam_member" "log_sink_role" {
  for_each = {
    deployer = "tf-apply-security"
    reader   = "tf-plan-security"
  }

  org_id = var.organization_id
  role   = "organizations/${var.organization_id}/roles/foundationLogSink${title(each.key)}"
  member = module.service_accounts.members[each.value]

  depends_on = [google_organization_iam_custom_role.log_sink]
}

# Reading the organization's logging settings makes Google create its audit log writer, and
# returns that account's real name. The iam root grants it access before the first sink exists.
resource "google_organization_iam_custom_role" "logging_settings" {
  org_id      = var.organization_id
  role_id     = "foundationLoggingSettingsReader"
  title       = "Foundation logging settings reader"
  description = "Used only by the iam pipeline. Reads, never changes, the organization's logging settings."
  permissions = ["logging.settings.get"]

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_organization_iam_member" "logging_settings_role" {
  for_each = toset(["tf-plan-iam", "tf-apply-iam"])

  org_id = var.organization_id
  role   = "organizations/${var.organization_id}/roles/foundationLoggingSettingsReader"
  member = module.service_accounts.members[each.key]

  depends_on = [google_organization_iam_custom_role.logging_settings]
}

# Publishing findings is a setting of the whole organization. Google's own role could also
# delete it, which would silence every alert.
resource "google_organization_iam_custom_role" "findings" {
  for_each = {
    deployer = ["securitycenter.notificationconfig.create", "securitycenter.notificationconfig.get", "securitycenter.notificationconfig.list", "securitycenter.notificationconfig.update"]
    reader   = ["securitycenter.notificationconfig.get", "securitycenter.notificationconfig.list"]
  }

  org_id      = var.organization_id
  role_id     = "foundationFindings${title(each.key)}"
  title       = "Foundation findings ${each.key}"
  description = "Used only by the security pipeline."
  permissions = each.value
  # Deleting a custom role removes every grant of it, and its ID cannot be reused for 37 days.
  lifecycle {
    prevent_destroy = true
  }
}

resource "google_organization_iam_member" "findings_role" {
  for_each = {
    deployer = "tf-apply-security"
    reader   = "tf-plan-security"
  }

  org_id = var.organization_id
  role   = "organizations/${var.organization_id}/roles/foundationFindings${title(each.key)}"
  member = module.service_accounts.members[each.value]

  depends_on = [google_organization_iam_custom_role.findings]
}

# Alerts are built on metrics that count log entries. The only Google role for those that this
# framework may grant could also shorten how long audit logs are kept. Seeing the metrics of
# another project needs access in that project, so these roles cover the organization.
resource "google_organization_iam_custom_role" "monitoring" {
  for_each = {
    deployer = [
      "logging.logMetrics.create",
      "logging.logMetrics.get",
      "logging.logMetrics.list",
      "logging.logMetrics.update",
      "monitoring.metricsScopes.link",
      "resourcemanager.projects.get",
    ]
    reader = [
      "logging.logMetrics.get",
      "logging.logMetrics.list",
      "resourcemanager.projects.get",
    ]
  }

  org_id      = var.organization_id
  role_id     = "foundationMonitoring${title(each.key)}"
  title       = "Foundation monitoring ${each.key}"
  description = "Used only by the observability pipeline."
  permissions = each.value
  # Deleting a custom role removes every grant of it, and its ID cannot be reused for 37 days.
  lifecycle {
    prevent_destroy = true
  }
}

resource "google_organization_iam_member" "monitoring_role" {
  for_each = {
    deployer = "tf-apply-observability"
    reader   = "tf-plan-observability"
  }

  org_id = var.organization_id
  role   = "organizations/${var.organization_id}/roles/foundationMonitoring${title(each.key)}"
  member = module.service_accounts.members[each.value]

  depends_on = [google_organization_iam_custom_role.monitoring]
}

# Google's roles for backups can delete them or restore over a running cluster. These can do
# neither. They are granted on the organization because the project of a cluster has no room
# left on its list of grantable roles, but GCP honours them only in projects tagged as cluster
# or backup projects. Backups can therefore not be sent to any other project.
resource "google_organization_iam_custom_role" "backup" {
  for_each = {
    deployer = [
      "gkebackup.backupChannels.create",
      "gkebackup.backupChannels.get",
      "gkebackup.backupChannels.list",
      "gkebackup.backupChannels.update",
      "gkebackup.backupPlans.create",
      "gkebackup.backupPlans.get",
      "gkebackup.backupPlans.list",
      "gkebackup.backupPlans.update",
      "gkebackup.operations.get",
      "gkebackup.restoreChannels.create",
      "gkebackup.restoreChannels.get",
      "gkebackup.restoreChannels.list",
      "gkebackup.restoreChannels.update",
    ]
    reader = [
      "gkebackup.backupChannels.get",
      "gkebackup.backupChannels.list",
      "gkebackup.backupPlans.get",
      "gkebackup.backupPlans.list",
      "gkebackup.restoreChannels.get",
      "gkebackup.restoreChannels.list",
    ]
  }

  org_id      = var.organization_id
  role_id     = "foundationBackup${title(each.key)}"
  title       = "Foundation backup ${each.key}"
  description = "Used only by the backup pipeline."
  permissions = each.value
  # Deleting a custom role removes every grant of it, and its ID cannot be reused for 37 days.
  lifecycle {
    prevent_destroy = true
  }
}

resource "google_organization_iam_member" "backup_role" {
  for_each = {
    deployer = "tf-apply-backup"
    reader   = "tf-plan-backup"
  }

  org_id = var.organization_id
  role   = "organizations/${var.organization_id}/roles/foundationBackup${title(each.key)}"
  member = module.service_accounts.members[each.value]

  condition {
    title       = "backup-and-cluster-projects-only"
    description = "Only where clusters or their backups live."
    expression  = "${local.grant_scopes.backup_project} || ${local.grant_scopes.cluster_project}"
  }

  depends_on = [google_organization_iam_custom_role.backup, google_tags_tag_value.role]
}

# The compliance scan searches the whole organization, and the verification reads metrics. Google's own viewer role could also
# export every resource and read the content of its configuration history.
resource "google_organization_iam_custom_role" "scan" {
  org_id      = var.organization_id
  role_id     = "foundationScanReader"
  title       = "Foundation scan reader"
  description = "Used only by the scan and the verification."
  permissions = [
    "cloudasset.assets.searchAllIamPolicies",
    "cloudasset.assets.searchAllResources",
    "monitoring.timeSeries.list",
    "serviceusage.services.use", # every search needs it, in the project of the account
  ]
  # Deleting a custom role removes every grant of it, and its ID cannot be reused for 37 days.
  lifecycle {
    prevent_destroy = true
  }
}

resource "google_organization_iam_member" "scan_role" {
  org_id = var.organization_id
  role   = "organizations/${var.organization_id}/roles/foundationScanReader"
  member = module.service_accounts.members["tf-verifier"]

  depends_on = [google_organization_iam_custom_role.scan]
}

# Budgets live on the billing account, which only the customer controls. Bootstrap defines the
# roles, and the billing administrator grants them there. Google's own role for this could
# also redirect the billing export, and has no version that only reads budgets.
resource "google_organization_iam_custom_role" "budget" {
  for_each = {
    deployer = ["billing.budgets.create", "billing.budgets.get", "billing.budgets.list", "billing.budgets.update"]
    reader   = ["billing.budgets.get", "billing.budgets.list"]
  }

  org_id      = var.organization_id
  role_id     = "foundationBudget${title(each.key)}"
  title       = "Foundation budget ${each.key}"
  description = "Used only by the finops pipeline, on the billing account."
  permissions = each.value
  # Deleting a custom role removes every grant of it, and its ID cannot be reused for 37 days.
  lifecycle {
    prevent_destroy = true
  }
}

# The IAM deployer may change grants only for roles on the approved lists, and each list only
# where it belongs: folders, any project, or projects carrying the matching role tag. GCP grants
# access when any one condition holds, so without the scope every list would apply to every
# project, and the union would include roles that read secrets or decrypt data. GCP allows 10
# roles per list, and one list per scope keeps each request within a single condition.
resource "google_organization_iam_member" "iam_deployer" {
  for_each = local.grant_scopes

  org_id = var.organization_id
  role   = each.key == "folders" ? "roles/resourcemanager.folderIamAdmin" : "roles/resourcemanager.projectIamAdmin"
  member = module.service_accounts.members["tf-apply-iam"]

  condition {
    title       = "approved-roles-only-${replace(each.key, "_", "-")}"
    description = "Limits which roles this account can grant or remove, and where."
    expression  = "${each.value} && api.getAttribute('iam.googleapis.com/modifiedGrantsByRole', []).hasOnly([${join(", ", [for role in local.grantable_roles[each.key] : "'${role}'"])}])"
  }

  depends_on = [google_tags_tag_value.role]
}

# Some roles that later stages need could read secrets, or change access on a key and then
# use it. Deny rules win over any role, so no deployment account can do either.
resource "google_iam_deny_policy" "deployers" {
  parent       = urlencode("cloudresourcemanager.googleapis.com/organizations/${var.organization_id}")
  name         = "limit-deployment-accounts"
  display_name = "Deployment accounts cannot read secrets or use keys"

  rules {
    description = "Pipelines manage secrets, keys, images, logs, clusters, backups and cost data but never use, change or delete their content."
    deny_rule {
      denied_principals = values(local.deployer_principals)
      denied_permissions = [
        "artifactregistry.googleapis.com/repositories.delete",
        "artifactregistry.googleapis.com/repositories.deleteArtifacts",
        "artifactregistry.googleapis.com/repositories.uploadArtifacts",
        "bigquery.googleapis.com/datasets.delete",
        "bigquery.googleapis.com/datasets.setIamPolicy",
        "bigquery.googleapis.com/tables.delete",
        "bigquery.googleapis.com/tables.export",
        "bigquery.googleapis.com/tables.getData",
        "bigquery.googleapis.com/tables.setIamPolicy",
        "bigquery.googleapis.com/tables.updateData",
        "cloudkms.googleapis.com/cryptoKeyVersions.destroy",
        # Disabling a key version makes cluster secrets and backups unreadable. Rotation
        # creates versions and never needs this.
        "cloudkms.googleapis.com/cryptoKeyVersions.update",
        "cloudkms.googleapis.com/cryptoKeyVersions.useToDecapsulate",
        "cloudkms.googleapis.com/cryptoKeyVersions.useToDecrypt",
        "cloudkms.googleapis.com/cryptoKeyVersions.useToEncrypt",
        "cloudkms.googleapis.com/cryptoKeyVersions.useToSign",
        "cloudkms.googleapis.com/cryptoKeys.delete",
        "cloudkms.googleapis.com/keyRings.delete",
        "container.googleapis.com/clusters.delete",
        "gkebackup.googleapis.com/backupPlans.delete",
        "gkebackup.googleapis.com/backupPlans.setIamPolicy",
        "gkebackup.googleapis.com/backups.delete",
        "gkebackup.googleapis.com/restorePlans.create",
        "gkebackup.googleapis.com/restorePlans.setIamPolicy",
        "gkebackup.googleapis.com/restores.create",
        "iam.googleapis.com/serviceAccountKeys.create",
        "logging.googleapis.com/buckets.delete",
        "logging.googleapis.com/logMetrics.delete",
        "logging.googleapis.com/logs.delete",
        "logging.googleapis.com/sinks.delete",
        "monitoring.googleapis.com/alertPolicies.delete",
        "pubsub.googleapis.com/topics.delete",
        "secretmanager.googleapis.com/secrets.delete",
        "secretmanager.googleapis.com/versions.access",
        "secretmanager.googleapis.com/versions.add",
        "secretmanager.googleapis.com/versions.destroy",
        "secretmanager.googleapis.com/versions.disable",
      ]
    }
  }

  # A cluster cannot be built without using the account of its nodes. The IAM deployer can
  # therefore grant that role, but no other pipeline, including itself, could make use of it.
  rules {
    description = "Only the gke deployer may run something as another service account."
    deny_rule {
      denied_principals  = [for name, principal in local.deployer_principals : principal if name != "tf-apply-gke"]
      denied_permissions = ["iam.googleapis.com/serviceAccounts.actAs"]
    }
  }

  # The role tag decides where the IAM deployer may grant which roles. Moving it would move
  # that power, so no pipeline may change the tag, its values or existing bindings.
  rules {
    description = "No pipeline may change the role tag or remove it from a project."
    deny_rule {
      denied_principals = values(local.deployer_principals)
      denied_permissions = [
        "cloudresourcemanager.googleapis.com/tagKeys.create",
        "cloudresourcemanager.googleapis.com/tagKeys.delete",
        "cloudresourcemanager.googleapis.com/tagKeys.setIamPolicy",
        "cloudresourcemanager.googleapis.com/tagKeys.update",
        "cloudresourcemanager.googleapis.com/tagValueBindings.delete",
        "cloudresourcemanager.googleapis.com/tagValues.create",
        "cloudresourcemanager.googleapis.com/tagValues.delete",
        "cloudresourcemanager.googleapis.com/tagValues.setIamPolicy",
        "cloudresourcemanager.googleapis.com/tagValues.update",
      ]
    }
  }

  rules {
    description = "Only the organization deployer may tag a project, when it creates it."
    deny_rule {
      denied_principals    = values(local.deployer_principals)
      exception_principals = [local.deployer_principals["tf-apply-organization"]]
      denied_permissions   = ["cloudresourcemanager.googleapis.com/tagValueBindings.create"]
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

# GCP makes whoever creates a folder its Folder Admin, and whoever creates a project its
# Owner. Deny rules override those grants, so this account can build the hierarchy but
# never change access to it, move it or delete it. Neither can it use the Owner role it
# keeps on every project for anything outside building projects: clusters, audit logs,
# firewalls, backups, keys and secrets belong to other pipelines.
resource "google_iam_deny_policy" "organization_deployer" {
  parent       = urlencode("cloudresourcemanager.googleapis.com/organizations/${var.organization_id}")
  name         = "limit-organization-deployer"
  display_name = "Organization deployer cannot use creator access"

  rules {
    description = "Access is granted by the iam root. Deletion needs a customer administrator."
    deny_rule {
      denied_principals = [local.deployer_principals["tf-apply-organization"]]
      denied_permissions = [
        "cloudresourcemanager.googleapis.com/folders.delete",
        "cloudresourcemanager.googleapis.com/folders.move",
        "cloudresourcemanager.googleapis.com/folders.setIamPolicy",
        "cloudresourcemanager.googleapis.com/projects.delete",
        "cloudresourcemanager.googleapis.com/projects.deleteBillingAssignment",
        "cloudresourcemanager.googleapis.com/projects.move",
        "cloudresourcemanager.googleapis.com/projects.setIamPolicy",
        "iam.googleapis.com/serviceAccountKeys.create",
        "iam.googleapis.com/serviceAccounts.setIamPolicy",
        "serviceusage.googleapis.com/services.disable",
      ]
    }
  }

  rules {
    description = "The Owner role of a creator must not reach workloads, audit logs, firewalls, backups, keys or secrets."
    deny_rule {
      denied_principals = [local.deployer_principals["tf-apply-organization"]]
      denied_permissions = [
        "artifactregistry.googleapis.com/repositories.setIamPolicy",
        "cloudkms.googleapis.com/cryptoKeys.setIamPolicy",
        "cloudkms.googleapis.com/cryptoKeys.update",
        "cloudkms.googleapis.com/keyRings.setIamPolicy",
        "compute.googleapis.com/firewalls.create",
        "compute.googleapis.com/firewalls.delete",
        "compute.googleapis.com/firewalls.update",
        "container.googleapis.com/clusters.create",
        "container.googleapis.com/clusters.getCredentials",
        "container.googleapis.com/clusters.update",
        "gkebackup.googleapis.com/backupPlans.update",
        "logging.googleapis.com/buckets.update",
        "logging.googleapis.com/sinks.create",
        "logging.googleapis.com/sinks.update",
        "pubsub.googleapis.com/topics.setIamPolicy",
        "secretmanager.googleapis.com/secrets.setIamPolicy",
        "storage.googleapis.com/buckets.setIamPolicy",
      ]
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_iam_deny_policy" "bootstrap" {
  parent       = urlencode("cloudresourcemanager.googleapis.com/folders/${google_folder.bootstrap.folder_id}")
  name         = "protect-bootstrap"
  display_name = "Pipelines cannot change bootstrap"

  rules {
    description = "Only a customer administrator may change state storage, federation or deployment accounts."
    deny_rule {
      # Every pipeline account, not only the two with organization-wide power, so that no
      # future grant can open a path into the folder that defines them all.
      denied_principals = values(local.deployer_principals)
      denied_permissions = [
        "cloudresourcemanager.googleapis.com/folders.delete",
        "cloudresourcemanager.googleapis.com/folders.setIamPolicy",
        "cloudresourcemanager.googleapis.com/projects.createBillingAssignment",
        "cloudresourcemanager.googleapis.com/projects.delete",
        "cloudresourcemanager.googleapis.com/projects.deleteBillingAssignment",
        "cloudresourcemanager.googleapis.com/projects.setIamPolicy",
        "cloudresourcemanager.googleapis.com/projects.update",
        "cloudresourcemanager.googleapis.com/projects.updateLiens",
        "iam.googleapis.com/serviceAccountKeys.create",
        "iam.googleapis.com/serviceAccounts.create",
        "iam.googleapis.com/serviceAccounts.delete",
        "iam.googleapis.com/serviceAccounts.disable",
        "iam.googleapis.com/serviceAccounts.setIamPolicy",
        "iam.googleapis.com/workloadIdentityPoolProviders.create",
        "iam.googleapis.com/workloadIdentityPoolProviders.update",
        "iam.googleapis.com/workloadIdentityPools.create",
        "iam.googleapis.com/workloadIdentityPools.update",
        "serviceusage.googleapis.com/services.disable",
        "serviceusage.googleapis.com/services.enable",
        "storage.googleapis.com/buckets.delete",
        "storage.googleapis.com/buckets.setIamPolicy",
        "storage.googleapis.com/buckets.update",
      ]
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}
