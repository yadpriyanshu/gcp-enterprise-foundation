mock_provider "google" {}

variables {
  project_id             = "customer-a-sec-x1"
  location               = "asia-south1"
  vulnerability_scanning = true
  labels                 = { owner = "platform-team" }
  repositories = {
    apps = { readers = ["serviceAccount:run@p.iam.gserviceaccount.com"], writers = ["serviceAccount:build@p.iam.gserviceaccount.com"] }
  }
}

run "separates_pull_and_push" {
  assert {
    condition = jsonencode({ for key, grant in google_artifact_registry_repository_iam_member.this : grant.member => grant.role }) == jsonencode({
      "serviceAccount:build@p.iam.gserviceaccount.com" = "roles/artifactregistry.writer"
      "serviceAccount:run@p.iam.gserviceaccount.com"   = "roles/artifactregistry.reader"
    })
    error_message = "Readers must not be able to push."
  }

  assert {
    condition     = google_artifact_registry_repository.this["apps"].docker_config[0].immutable_tags && google_artifact_registry_repository.this["apps"].vulnerability_scanning_config[0].enablement_config == "INHERITED"
    error_message = "Tags must be fixed and images scanned."
  }

  assert {
    condition     = output.repository_urls["apps"] == "asia-south1-docker.pkg.dev/customer-a-sec-x1/apps"
    error_message = "Later stages need the address of the repository."
  }
}

run "clusters_run_only_listed_images" {
  command = plan
  variables {
    cluster_projects = { gkep = "customer-a-gkep-x1" }
    allowed_images   = ["registry.example.com/base/*"]
  }
  assert {
    condition = jsonencode([for pattern in google_binary_authorization_policy.this["gkep"].admission_whitelist_patterns : pattern.name_pattern]) == jsonencode([
      "asia-south1-docker.pkg.dev/customer-a-sec-x1/apps/**", "registry.example.com/base/*",
    ])
    error_message = "Only the customer's repositories and listed sources may be used."
  }
  assert {
    condition     = google_binary_authorization_policy.this["gkep"].default_admission_rule[0].evaluation_mode == "ALWAYS_DENY"
    error_message = "Every other image must be refused."
  }
}

run "rejects_an_open_pattern" {
  command = plan
  variables {
    allowed_images = ["**"]
  }
  expect_failures = [var.allowed_images]
}

run "rejects_public_access" {
  command = plan
  variables {
    repositories = { apps = { readers = ["allUsers"] } }
  }
  expect_failures = [var.repositories]
}

run "rejects_a_wildcard_inside_a_name" {
  command = plan
  variables {
    allowed_images = ["docker.io/l**"]
  }
  expect_failures = [var.allowed_images]
}

run "rejects_a_whole_registry" {
  command = plan
  variables {
    allowed_images = ["docker.io/**"]
  }
  expect_failures = [var.allowed_images]
}

run "accepts_paths_and_digests" {
  command = plan
  variables {
    cluster_projects = { gkep = "customer-a-gkep-x1" }
    allowed_images   = ["docker.io/library/nginx", "gcr.io/distroless/**", "registry.example.com/base/app@sha256:0123abcd"]
  }
}

run "removes_old_untagged_images" {
  command = plan
  assert {
    condition     = alltrue([for repository in google_artifact_registry_repository.this : length(repository.cleanup_policies) == 2 && !repository.cleanup_policy_dry_run])
    error_message = "Untagged images must be cleaned up for real, not only reported."
  }
}
