mock_provider "google" {}

variables {
  organization_id = "123456789012"
  folders = {
    production = { display_name = "Production" }
    sandbox    = { display_name = "Sandbox" }
    payments   = { display_name = "Payments", parent = "production" }
  }
}

run "creates_protected_tree" {
  assert {
    condition     = alltrue([for folder in google_folder.top : folder.parent == "organizations/123456789012"]) && length(google_folder.top) == 2
    error_message = "Top-level folders must sit directly under the organization."
  }

  assert {
    condition     = google_folder.nested["payments"].parent == google_folder.top["production"].name
    error_message = "A nested folder must sit under its parent."
  }

  assert {
    condition     = alltrue([for folder in merge(google_folder.top, google_folder.nested) : folder.deletion_protection])
    error_message = "Every folder must be protected from deletion."
  }

  assert {
    condition     = toset(keys(output.folder_ids)) == toset(["production", "sandbox", "payments"])
    error_message = "Every folder must be published by its key."
  }
}

run "rejects_unknown_parent" {
  command = plan
  variables {
    folders = { payments = { display_name = "Payments", parent = "production" } }
  }
  expect_failures = [var.folders]
}

run "rejects_third_level" {
  command = plan
  variables {
    folders = {
      one   = { display_name = "One" }
      two   = { display_name = "Two", parent = "one" }
      three = { display_name = "Three", parent = "two" }
    }
  }
  expect_failures = [var.folders]
}

run "rejects_duplicate_siblings" {
  command = plan
  variables {
    folders = { a = { display_name = "Shared" }, b = { display_name = "shared" } }
  }
  expect_failures = [var.folders]
}

run "rejects_bad_name" {
  command = plan
  variables {
    folders = { a = { display_name = "R&D" } }
  }
  expect_failures = [var.folders]
}
