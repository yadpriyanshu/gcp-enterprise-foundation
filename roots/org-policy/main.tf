# Stage 3: the mandatory baseline, set before any project exists.
locals {
  organization = var.customer.spec.organization

  controls = {
    for name, control in yamldecode(file("${path.module}/../../baselines/controls.yaml")).controls :
    name => control if can(control.constraint)
  }

  allowed_values = {
    allowed_regions = [for region in var.customer.spec.regions.allowed : "in:${region}-locations"]

    # The directory ID covers the customer's people as well as service accounts and
    # federated identities in this organization. The organization's own principal set
    # leaves people out.
    own_directory = ["is:${local.organization.directory_customer_id}"]

    # Tokens may last longer than one hour for this account only: node pool changes outlast
    # one hour, and the apply job's timeout matches the longer token.
    gke_deployer = ["tf-apply-gke@${var.identity_project_id}.iam.gserviceaccount.com"]
  }

  policies = {
    for control in values(local.controls) : control.constraint => {
      enforce        = control.rule == "enforce"
      deny_all       = control.rule == "deny_all"
      allowed_values = control.rule == "allow" ? control.values : lookup(local.allowed_values, control.rule, [])
    }
  }
}

module "organization_policies" {
  source = "../../modules/organization-policies"

  organization_id = local.organization.organization_id
  policies        = local.policies
  exceptions = {
    for item in var.exceptions : "${item.control} ${item.scope}" => {
      constraint     = local.controls[item.control].constraint
      scope          = item.scope
      allowed_values = coalesce(item.allowed_values, [])
    } if contains(keys(local.controls), item.control)
  }
}

# Google sets some of these policies on new organizations. They are adopted, because
# creating a policy that already exists fails.
import {
  for_each = setintersection(
    [for name in local.organization.existing_policies : trimprefix(name, "constraints/")],
    keys(local.policies),
  )

  to = module.organization_policies.google_org_policy_policy.baseline[each.key]
  id = "organizations/${local.organization.organization_id}/policies/${each.key}"
}
