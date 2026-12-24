mock_provider "google" {}

variables {
  grants = {
    folder  = { scope = "folders/1", role = "roles/compute.viewer", member = "group:a@example.com" }
    project = { scope = "projects/example-project", role = "roles/logging.viewer", member = "serviceAccount:x@example-project.iam.gserviceaccount.com" }
  }
}

run "adds_single_grants" {
  assert {
    condition     = google_folder_iam_member.this["folder"].folder == "folders/1" && google_project_iam_member.this["project"].project == "example-project"
    error_message = "Each grant must land on its own scope."
  }

  assert {
    condition     = length(output.scopes) == 2
    error_message = "Every grant must be reported."
  }
}

run "rejects_basic_role" {
  command = plan
  variables {
    grants = { x = { scope = "folders/1", role = "roles/owner", member = "group:a@example.com" } }
  }
  expect_failures = [var.grants]
}

run "rejects_single_person" {
  command = plan
  variables {
    grants = { x = { scope = "folders/1", role = "roles/compute.viewer", member = "user:a@example.com" } }
  }
  expect_failures = [var.grants]
}

run "rejects_organization_scope" {
  command = plan
  variables {
    grants = { x = { scope = "organizations/1", role = "roles/compute.viewer", member = "group:a@example.com" } }
  }
  expect_failures = [var.grants]
}

run "rejects_same_grant_twice" {
  command = plan
  variables {
    grants = {
      x = { scope = "folders/1", role = "roles/compute.viewer", member = "group:a@example.com" }
      y = { scope = "folders/1", role = "roles/compute.viewer", member = "group:a@example.com" }
    }
  }
  expect_failures = [var.grants]
}
