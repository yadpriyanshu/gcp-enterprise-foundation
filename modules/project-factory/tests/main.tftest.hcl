mock_provider "google" {}

variables {
  billing_account_id = "AAAAAA-BBBBBB-CCCCCC"
  projects = {
    logs = { project_id = "example-logs-x1", name = "Audit logging", folder_id = "1", apis = ["logging.googleapis.com"], labels = {}, critical = true }
    shop = { project_id = "example-shop-x1", name = "Shop", folder_id = "2", labels = {} }
  }
}

run "creates_protected_projects" {
  assert {
    condition = alltrue([
      for project in google_project.this :
      project.deletion_policy == "PREVENT" && !project.auto_create_network && project.billing_account == "AAAAAA-BBBBBB-CCCCCC"
    ])
    error_message = "Every project must be protected, billed to the customer and have no default network."
  }

  assert {
    condition     = keys(google_resource_manager_lien.this) == ["logs"] && google_resource_manager_lien.this["logs"].parent == "projects/${google_project.this["logs"].number}"
    error_message = "Only critical projects need a lien."
  }

  assert {
    condition     = keys(google_project_service.this) == ["logs logging.googleapis.com"] && !google_project_service.this["logs logging.googleapis.com"].disable_on_destroy
    error_message = "Listed APIs must be enabled, and never disabled automatically."
  }
}

run "rejects_invalid_id" {
  command = plan
  variables {
    projects = { x = { project_id = "Bad-", name = "Shop", folder_id = "2", labels = {} } }
  }
  expect_failures = [var.projects]
}

run "rejects_project_outside_a_folder" {
  command = plan
  variables {
    projects = { x = { project_id = "example-shop-x1", name = "Shop", folder_id = "", labels = {} } }
  }
  expect_failures = [var.projects]
}

run "rejects_invalid_billing_account" {
  command = plan
  variables {
    billing_account_id = "none"
  }
  expect_failures = [var.billing_account_id]
}
