mock_provider "google" {}

variables {
  customer = {
    spec = {
      organization = { organization_id = "123456789012", directory_customer_id = "C01234567", existing_policies = [] }
      regions      = { allowed = ["asia-south1", "asia-south2"] }
    }
  }
  exceptions          = [{ control = "foundation.auditLogRouting", scope = "projects/example-site" }]
  identity_project_id = "customer-a-iden-x1"
}

run "enforces_every_control" {
  command = plan

  assert {
    condition     = length(output.enforced_constraints) == length(local.controls) && length(local.controls) == 20
    error_message = "Every control that names a constraint must be enforced."
  }

  assert {
    condition     = local.policies["iam.allowedPolicyMemberDomains"].allowed_values[0] == "is:C01234567" && length(local.policies["iam.allowedPolicyMemberDomains"].allowed_values) == 1
    error_message = "Only the customer's own directory may receive access."
  }

  assert {
    condition     = length(output.exceptions) == 0
    error_message = "A control without a constraint has nothing to lift."
  }
}

run "backstops_and_token_lifetime" {
  command = plan

  assert {
    condition     = jsonencode(local.policies["iam.allowServiceAccountCredentialLifetimeExtension"].allowed_values) == jsonencode(["tf-apply-gke@customer-a-iden-x1.iam.gserviceaccount.com"])
    error_message = "Only the gke deployer may hold tokens longer than one hour."
  }

  assert {
    condition     = local.policies["compute.restrictVpcPeering"].deny_all && jsonencode(local.policies["compute.restrictLoadBalancerCreationForTypes"].allowed_values) == jsonencode(["in:INTERNAL"])
    error_message = "Peering and public load balancers are blocked outside Terraform as well."
  }
}

run "list_exception_adds_only_its_values" {
  command = plan
  variables {
    exceptions = [{ control = "gcp.resourceLocations", scope = "projects/example-site", allowed_values = ["in:asia-east1-locations"] }]
  }

  assert {
    condition     = module.organization_policies.exceptions == ["gcp.resourceLocations projects/example-site"] || length(output.exceptions) == 1
    error_message = "The approved exception must be set."
  }
}
