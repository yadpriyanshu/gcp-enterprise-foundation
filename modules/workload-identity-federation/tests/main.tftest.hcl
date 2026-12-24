mock_provider "google" {}

variables {
  project_id           = "example-identity"
  project_number       = "123456789012"
  github_repository_id = "111"
  github_owner_id      = "222"
  framework_repository = "example-org/framework"
  workflows            = ["reusable-terraform-plan.yml"]
  framework_refs       = ["0123456789abcdef0123456789abcdef01234567"]
  environments         = ["plan-iam", "apply-iam"]
}

run "condition_is_exact" {
  assert {
    condition     = google_iam_workload_identity_pool_provider.github.attribute_condition == "assertion.repository_id == '111' && assertion.repository_owner_id == '222' && assertion.ref == 'refs/heads/main' && assertion.runner_environment == 'github-hosted' && assertion.job_workflow_ref in ['example-org/framework/.github/workflows/reusable-terraform-plan.yml@0123456789abcdef0123456789abcdef01234567'] && assertion.environment in ['apply-iam', 'plan-iam']"
    error_message = "The federation condition changed. Review it as a security change."
  }

  assert {
    condition     = output.environment_principals["apply-iam"] == "principalSet://iam.googleapis.com/projects/123456789012/locations/global/workloadIdentityPools/github/attribute.environment/apply-iam"
    error_message = "Principals must be limited to one environment."
  }

  assert {
    condition     = !strcontains(google_iam_workload_identity_pool_provider.github.attribute_condition, "startsWith")
    error_message = "A prefix match would accept unreviewed branches and new workflow files."
  }

  assert {
    condition     = google_iam_workload_identity_pool_provider.github.attribute_mapping["attribute.workflow_sha"] == "assertion.job_workflow_sha"
    error_message = "Audit logs must show which framework commit asked for a token."
  }
}

run "every_workflow_at_every_release" {
  variables {
    workflows      = ["reusable-terraform-plan.yml", "reusable-terraform-apply.yml"]
    framework_refs = ["0123456789abcdef0123456789abcdef01234567", "refs/tags/v1.4.0"]
  }

  assert {
    condition     = length(local.workflow_refs) == 4 && contains(local.workflow_refs, "example-org/framework/.github/workflows/reusable-terraform-apply.yml@refs/tags/v1.4.0")
    error_message = "Each listed workflow must be accepted at each approved release, and nothing else."
  }
}

run "rejects_repository_name" {
  command = plan
  variables {
    github_repository_id = "example-org/customer-a"
  }
  expect_failures = [var.github_repository_id]
}

run "rejects_owner_name" {
  command = plan
  variables {
    github_owner_id = "example-org"
  }
  expect_failures = [var.github_owner_id]
}

run "rejects_condition_injection" {
  command = plan
  variables {
    branch = "main' || true || 'x' == 'x"
  }
  expect_failures = [var.branch]
}

run "rejects_no_environments" {
  command = plan
  variables {
    environments = []
  }
  expect_failures = [var.environments]
}

run "rejects_branch_as_release" {
  command = plan
  variables {
    framework_refs = ["refs/heads/main"]
  }
  expect_failures = [var.framework_refs]
}

run "rejects_short_sha" {
  command = plan
  variables {
    framework_refs = ["0123456"]
  }
  expect_failures = [var.framework_refs]
}

run "rejects_injection_through_release" {
  command = plan
  variables {
    framework_refs = ["refs/tags/v1.0.0' || true || 'x"]
  }
  expect_failures = [var.framework_refs]
}

run "rejects_workflow_prefix" {
  command = plan
  variables {
    workflows = ["reusable-"]
  }
  expect_failures = [var.workflows]
}

run "rejects_broad_repository" {
  command = plan
  variables {
    framework_repository = "example-org/"
  }
  expect_failures = [var.framework_repository]
}
