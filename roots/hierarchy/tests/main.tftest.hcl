mock_provider "google" {}

variables {
  customer = {
    spec = {
      organization = { organization_id = "123456789012" }
      hierarchy = {
        display_names = {
          networking    = "Networking"
          nonproduction = "Non-production"
          production    = "Production"
          sandbox       = "Sandbox"
          security      = "Security"
        }
        additional_folders = { payments = { display_name = "Payments", parent = "production" } }
      }
    }
  }
}

run "publishes_every_folder" {
  assert {
    condition     = length(output.folder_ids) == 6
    error_message = "Expected five foundation folders and one additional folder."
  }
}

run "foundation_folders_are_mandatory" {
  command = plan
  variables {
    customer = {
      spec = {
        organization = { organization_id = "123456789012" }
        hierarchy    = { display_names = { production = "Production" }, additional_folders = {} }
      }
    }
  }
  expect_failures = [var.customer]
}

run "adopts_existing_folders" {
  command   = plan
  state_key = "adoption"

  variables {
    customer = {
      spec = {
        organization = { organization_id = "123456789012" }
        hierarchy = {
          display_names = {
            networking    = "Networking"
            nonproduction = "Non-production"
            production    = "Production"
            sandbox       = "Sandbox"
            security      = "Security"
          }
          existing_folder_ids = { production = "111" }
          additional_folders  = { payments = { display_name = "Payments", parent = "production", existing_folder_id = "222" } }
        }
      }
    }
  }

  override_resource {
    target = module.hierarchy.google_folder.top["production"]
    values = { folder_id = "111", name = "folders/111" }
  }

  override_resource {
    target = module.hierarchy.google_folder.nested["payments"]
    values = { folder_id = "222", name = "folders/222" }
  }

  assert {
    condition     = local.existing["production"].id == "111" && !local.existing["production"].nested && local.existing["payments"].nested
    error_message = "Existing folders must be imported into the right resource, not created again."
  }
}
