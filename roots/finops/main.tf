# Stage 10: warns about spending and prepares a place for detailed cost data.
locals {
  customer_id = var.customer.metadata.customer_id
  spec        = var.customer.spec
  project_id  = var.interfaces.projects.project_ids["fin"]

  labels = {
    customer_id = local.customer_id
    environment = "shared"
    application = "foundation"
    cost_center = local.spec.projects.cost_center
    owner       = local.spec.projects.owner
  }
}

module "budget" {
  source = "../../modules/finops/budgets"

  billing_account_id = local.spec.organization.billing_account_id
  organization_id    = local.spec.organization.organization_id
  project_id         = local.project_id
  name               = "${local.customer_id} monthly budget"
  amount             = local.spec.finops.budget_amount
  currency           = local.spec.finops.currency
  thresholds         = local.spec.finops.alert_thresholds
  emails             = local.spec.finops.alert_emails
  labels             = local.labels
}

module "billing_export" {
  source = "../../modules/finops/billing-export"

  project_id = local.project_id
  location   = coalesce(local.spec.finops.export_location, local.spec.regions.primary)
  labels     = local.labels
}
