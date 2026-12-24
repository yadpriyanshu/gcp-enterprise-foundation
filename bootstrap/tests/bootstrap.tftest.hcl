mock_provider "google" {}

variables {
  customer_id          = "customer-a"
  organization_id      = "123456789012"
  billing_account_id   = "AAAAAA-BBBBBB-CCCCCC"
  region               = "asia-south1"
  project_suffix       = "x1"
  cost_center          = "platform"
  owner                = "platform-team"
  github_repository_id = "111"
  github_owner_id      = "222"
  framework_repository = "example-org/framework"
  framework_refs       = ["0123456789abcdef0123456789abcdef01234567"]
  secondary_region     = "asia-south2"
  lock_retention       = true
}

run "bootstrap" {
  command = plan

  assert {
    condition     = length(module.service_accounts.emails) == 19
    error_message = "Expected nine plan accounts, nine apply accounts and one verifier."
  }

  assert {
    condition     = length(module.state_backend.bucket_names) == 5
    error_message = "Expected five buckets."
  }

  assert {
    condition     = alltrue([for project in google_project.this : project.deletion_policy == "PREVENT" && !project.auto_create_network])
    error_message = "Bootstrap projects must be protected and have no default network."
  }

  assert {
    condition = length(google_project_iam_audit_config.this) == 2 && alltrue([
      for config in google_project_iam_audit_config.this : config.service == "allServices" && length(config.audit_log_config) == 3
    ])
    error_message = "Both projects must record all Data Access logs."
  }

  assert {
    condition     = alltrue([for grant in google_organization_iam_member.deployer : !contains(["roles/owner", "roles/editor", "roles/resourcemanager.folderAdmin", "roles/resourcemanager.organizationAdmin"], grant.role)])
    error_message = "A deployer received a role that can administer the organization."
  }

  assert {
    condition = length(setintersection(
      google_iam_deny_policy.organization_deployer.rules[0].deny_rule[0].denied_permissions,
      [for action in ["setIamPolicy", "move", "delete"] : "cloudresourcemanager.googleapis.com/folders.${action}"],
    )) == 3
    error_message = "Creating a folder must not give the deployer lasting control over it."
  }

  assert {
    condition = alltrue(flatten([
      for role in google_organization_iam_custom_role.project : [
        for permission in role.permissions : !endswith(permission, "setIamPolicy") && !endswith(permission, "delete")
      ]
    ]))
    error_message = "The project roles must not grant access or delete anything."
  }

  assert {
    condition     = alltrue([for permission in google_organization_iam_custom_role.scan.permissions : startswith(permission, "cloudasset.assets.searchAll") || contains(["monitoring.timeSeries.list", "serviceusage.services.use"], permission)])
    error_message = "The scan must only search and read metrics. It must not export or change anything."
  }

  assert {
    condition     = contains(google_iam_deny_policy.bootstrap.rules[0].deny_rule[0].denied_permissions, "cloudresourcemanager.googleapis.com/projects.updateLiens")
    error_message = "The organization deployer must not remove the liens on bootstrap projects."
  }

  assert {
    condition     = length(google_organization_iam_member.iam_deployer) == 9 && alltrue([for grant in google_organization_iam_member.iam_deployer : length(grant.condition) == 1 && strcontains(grant.condition[0].expression, "hasOnly(['roles/")])
    error_message = "The IAM deployer must be limited to approved roles."
  }

  assert {
    condition     = length(google_iam_deny_policy.deployers.rules[1].deny_rule[0].denied_principals) == 18
    error_message = "Only the gke deployer may use other service accounts."
  }

  assert {
    condition     = strcontains(output.federation_condition, "assertion.repository_id == '111'")
    error_message = "Federation must be limited to this customer's repository."
  }

  assert {
    condition     = length(google_iam_deny_policy.deployers.rules[0].deny_rule[0].denied_principals) == 19
    error_message = "No deployment account may read secrets, use keys or create them."
  }

  assert {
    condition = alltrue(flatten([
      for role in google_organization_iam_custom_role.log_sink : [for permission in role.permissions : startswith(permission, "logging.sinks.") && !endswith(permission, "delete")]
    ]))
    error_message = "The log sink roles must cover sinks only and delete nothing."
  }

  assert {
    condition = alltrue(flatten([
      for role in google_organization_iam_custom_role.findings : [for permission in role.permissions : startswith(permission, "securitycenter.notificationconfig.") && !endswith(permission, "delete")]
    ]))
    error_message = "The findings roles must cover notifications only and delete nothing."
  }

  assert {
    condition = alltrue(flatten([
      for role in google_organization_iam_custom_role.monitoring : [
        for permission in role.permissions : !endswith(permission, "delete") && (startswith(permission, "logging.logMetrics.") || contains(["monitoring.metricsScopes.link", "resourcemanager.projects.get"], permission))
      ]
    ]))
    error_message = "The monitoring roles must cover metrics only and delete nothing."
  }

  assert {
    condition = alltrue(flatten([
      for role in google_organization_iam_custom_role.budget : [for permission in role.permissions : startswith(permission, "billing.budgets.") && !endswith(permission, "delete")]
    ]))
    error_message = "The budget roles must cover budgets only and delete nothing."
  }

  assert {
    condition = length(setintersection(
      google_iam_deny_policy.deployers.rules[0].deny_rule[0].denied_permissions,
      ["bigquery.googleapis.com/datasets.delete", "bigquery.googleapis.com/tables.delete", "bigquery.googleapis.com/tables.getData"],
    )) == 3
    error_message = "No pipeline may read or delete cost data."
  }

  assert {
    condition = length(setintersection(
      google_iam_deny_policy.deployers.rules[0].deny_rule[0].denied_permissions,
      ["logging.googleapis.com/logMetrics.delete", "monitoring.googleapis.com/alertPolicies.delete"],
    )) == 2
    error_message = "No pipeline may remove an alert."
  }

  assert {
    condition = length(setintersection(
      google_iam_deny_policy.deployers.rules[0].deny_rule[0].denied_permissions,
      ["secretmanager.googleapis.com/versions.access", "secretmanager.googleapis.com/versions.add", "artifactregistry.googleapis.com/repositories.uploadArtifacts"],
    )) == 3
    error_message = "No pipeline may read or replace a secret, or push an image."
  }

  assert {
    condition = length(setintersection(
      google_iam_deny_policy.deployers.rules[0].deny_rule[0].denied_permissions,
      ["cloudkms.googleapis.com/cryptoKeyVersions.destroy", "cloudkms.googleapis.com/cryptoKeys.delete", "logging.googleapis.com/buckets.delete", "logging.googleapis.com/sinks.delete"],
    )) == 4
    error_message = "No pipeline may destroy keys or stop audit logging."
  }

  assert {
    condition     = length(google_organization_iam_audit_config.this) == 5 && length(google_organization_iam_audit_config.this["cloudkms.googleapis.com"].audit_log_config) == 2
    error_message = "Use of keys, secrets and identities must be recorded in every project."
  }

  assert {
    condition = alltrue([
      for key, grant in google_organization_iam_member.iam_deployer :
      key == "folders" ? startswith(grant.condition[0].expression, "resource.type == 'cloudresourcemanager.googleapis.com/Folder' && ") :
      key == "projects" ? startswith(grant.condition[0].expression, "resource.type == 'cloudresourcemanager.googleapis.com/Project' && ") :
      startswith(grant.condition[0].expression, "resource.matchTag('123456789012/foundation-role', '")
    ])
    error_message = "Every list of grantable roles must be limited to where it belongs. Otherwise the lists add up on every project."
  }

  assert {
    condition     = strcontains(google_organization_iam_member.iam_deployer["security_project"].condition[0].expression, "'security') && ") && strcontains(google_organization_iam_member.iam_deployer["security_project"].condition[0].expression, "'roles/secretmanager.admin'")
    error_message = "Secret Manager administration may only be granted in the security project."
  }

  assert {
    condition     = !anytrue([for role in local.grantable_roles.projects : !contains(["roles/iam.securityReviewer", "roles/logging.viewer", "roles/monitoring.viewer"], role)])
    error_message = "The list that applies to every project must stay read-only."
  }

  assert {
    condition     = alltrue([for grant in google_organization_iam_member.backup_role : strcontains(grant.condition[0].expression, "'backup')") && strcontains(grant.condition[0].expression, "'cluster')")])
    error_message = "Backup channels must not be creatable in any project other than cluster and backup projects."
  }

  assert {
    condition     = length(google_tags_tag_value.role) == 7 && google_tags_tag_key.role.short_name == "foundation-role"
    error_message = "Every tagged list needs its tag value."
  }

  assert {
    condition = alltrue([
      for grant in local.organization_grants : grant.role != "roles/orgpolicy.policyAdmin" || grant.account == "tf-apply-orgpolicy"
    ])
    error_message = "Only the organization policy deployer may change organization policy. The account that builds projects must not."
  }

  assert {
    condition     = contains(google_iam_deny_policy.organization_deployer.rules[1].deny_rule[0].denied_permissions, "container.googleapis.com/clusters.getCredentials") && contains(google_iam_deny_policy.organization_deployer.rules[1].deny_rule[0].denied_permissions, "logging.googleapis.com/buckets.update")
    error_message = "The Owner role the organization deployer gets by creating a project must not reach clusters or audit log retention."
  }

  assert {
    condition     = contains(google_iam_deny_policy.deployers.rules[0].deny_rule[0].denied_permissions, "cloudkms.googleapis.com/cryptoKeyVersions.update")
    error_message = "No pipeline may disable the key version that protects cluster secrets and backups."
  }

  assert {
    condition = anytrue([for rule in google_iam_deny_policy.deployers.rules :
      rule.deny_rule[0].exception_principals != null && length(coalesce(rule.deny_rule[0].exception_principals, [])) == 1 && length(rule.deny_rule[0].denied_permissions) == 1 && contains(rule.deny_rule[0].denied_permissions, "cloudresourcemanager.googleapis.com/tagValueBindings.create")
    ])
    error_message = "Only the organization deployer may tag projects."
  }

  assert {
    condition     = length(google_iam_deny_policy.bootstrap.rules[0].deny_rule[0].denied_principals) == 19
    error_message = "No pipeline account at all may change bootstrap."
  }

  assert {
    condition     = google_logging_organization_settings.this.storage_location == "asia-south1"
    error_message = "New log buckets must stay in the customer's region."
  }

  assert {
    condition     = strcontains(output.federation_condition, "reusable-terraform-apply.yml@0123456789abcdef0123456789abcdef01234567") && !strcontains(output.federation_condition, "startsWith")
    error_message = "Only the approved framework release may deploy."
  }

  assert {
    condition     = toset(module.federation.environment_principals == null ? [] : keys(module.federation.environment_principals)) == toset(concat(["scan"], flatten([for f in local.functions : ["plan-${f}", "apply-${f}"]])))
    error_message = "Every function needs its own plan and apply environment, and the scan its own."
  }

  assert {
    condition     = module.state_backend.bucket_names["state"] == "customer-a-stat-x1-state"
    error_message = "The state bucket name changed. The pipeline derives it from the project."
  }
}

run "plan_accounts_are_separated_by_function" {
  command = plan

  assert {
    condition = alltrue([
      for function in local.functions :
      module.service_accounts.members["tf-plan-${function}"] != null
    ])
    error_message = "Each function needs a plan account."
  }

  assert {
    condition     = local.environments[0] == "scan" && !contains(local.environments, "plan")
    error_message = "No environment may unlock every plan account at once."
  }
}

run "rejects_missing_second_region" {
  command = plan
  variables {
    secondary_region = "europe-west1"
  }
  expect_failures = [var.secondary_region]
}
