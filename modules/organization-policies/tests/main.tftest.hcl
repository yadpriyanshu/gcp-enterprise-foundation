mock_provider "google" {}

variables {
  organization_id = "123456789012"
  policies = {
    "storage.publicAccessPrevention" = { enforce = true }
    "compute.vmExternalIpAccess"     = { deny_all = true }
    "gcp.resourceLocations"          = { allowed_values = ["in:asia-south1-locations"] }
  }
  exceptions = {
    site   = { constraint = "storage.publicAccessPrevention", scope = "projects/example-site" }
    vm     = { constraint = "compute.vmExternalIpAccess", scope = "folders/123", allowed_values = ["projects/example-site/zones/asia-south1-a/instances/bastion"] }
    region = { constraint = "gcp.resourceLocations", scope = "projects/example-site", allowed_values = ["in:asia-east1-locations"] }
  }
}

run "sets_baseline_and_exceptions" {
  command = plan

  assert {
    condition = alltrue([
      google_org_policy_policy.baseline["storage.publicAccessPrevention"].spec[0].rules[0].enforce == "TRUE",
      google_org_policy_policy.baseline["compute.vmExternalIpAccess"].spec[0].rules[0].deny_all == "TRUE",
      google_org_policy_policy.baseline["gcp.resourceLocations"].spec[0].rules[0].values[0].allowed_values == tolist(["in:asia-south1-locations"]),
    ])
    error_message = "The baseline must be enforced exactly as given."
  }

  assert {
    condition     = google_org_policy_policy.exception["site"].spec[0].rules[0].enforce == "FALSE" && google_org_policy_policy.exception["site"].parent == "projects/example-site"
    error_message = "An exception must lift the constraint for its own scope."
  }

  assert {
    condition     = google_org_policy_policy.exception["vm"].spec[0].rules[0].allow_all == null && google_org_policy_policy.exception["vm"].spec[0].rules[0].values[0].allowed_values == tolist(["projects/example-site/zones/asia-south1-a/instances/bastion"]) && google_org_policy_policy.exception["vm"].spec[0].inherit_from_parent == false
    error_message = "A list exception must add only its named values, and must not merge with the organization's denial."
  }

  assert {
    condition     = google_org_policy_policy.exception["region"].spec[0].rules[0].values[0].allowed_values == tolist(["in:asia-south1-locations", "in:asia-east1-locations"])
    error_message = "A region exception keeps the baseline regions and adds one."
  }
}

run "rejects_list_exception_without_values" {
  command = plan
  variables {
    exceptions = { all = { constraint = "gcp.resourceLocations", scope = "projects/example-site" } }
  }
  expect_failures = [var.exceptions]
}

run "rejects_allow_everything" {
  command = plan
  variables {
    exceptions = { all = { constraint = "gcp.resourceLocations", scope = "projects/example-site", allowed_values = ["all"] } }
  }
  expect_failures = [var.exceptions]
}

run "rejects_values_on_boolean_constraint" {
  command = plan
  variables {
    exceptions = { x = { constraint = "storage.publicAccessPrevention", scope = "projects/example-site", allowed_values = ["x"] } }
  }
  expect_failures = [var.exceptions]
}

run "rejects_policy_without_effect" {
  command = plan
  variables {
    policies   = { "gcp.resourceLocations" = { allowed_values = [] } }
    exceptions = {}
  }
  expect_failures = [var.policies]
}

run "rejects_organization_exception" {
  command = plan
  variables {
    exceptions = { all = { constraint = "storage.publicAccessPrevention", scope = "organizations/123456789012" } }
  }
  expect_failures = [var.exceptions]
}

run "rejects_unknown_constraint" {
  command = plan
  variables {
    exceptions = { x = { constraint = "example.unknown", scope = "projects/example-site" } }
  }
  expect_failures = [var.exceptions]
}
