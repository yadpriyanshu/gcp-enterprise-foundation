mock_provider "google" {}

variables {
  customer = {
    metadata = { customer_id = "customer-a" }
    spec = {
      organization = { organization_id = "123456789012", billing_account_id = "AAAAAA-BBBBBB-CCCCCC" }
      gke          = { enabled = true, environments = ["prod"] }
      security     = { vulnerability_scanning = true, image_repositories = {} }
      projects = {
        id_suffix   = "x1"
        cost_center = "platform"
        owner       = "platform-team"
        additional = {
          shop = { display_name = "Shop", folder = "production", environment = "prod", application = "shop", apis = [], owner = "shop-team" }
          # Must not weaken a foundation project.
          kms = { display_name = "Other", folder = "sandbox", environment = "sandbox", application = "x", apis = [] }
        }
      }
    }
  }
  interfaces = {
    hierarchy = { folder_ids = { security = "1", networking = "2", production = "3", nonproduction = "4", sandbox = "5" } }
  }
}

run "places_every_project" {
  assert {
    condition     = !contains(local.projects["sec"].apis, "containerscanning.googleapis.com")
    error_message = "Paid scanning must stay off while there are no repositories."
  }

  assert {
    condition     = jsonencode(output.project_ids) == jsonencode({ for key in ["logs", "sec", "fin", "kms", "netp", "netn", "gkep", "bkup", "shop"] : key => "customer-a-${key}-x1" })
    error_message = "Expected six foundation projects, one for the cluster, one for its backups and one additional project."
  }

  assert {
    condition = alltrue([
      local.projects["gkep"].critical && local.projects["gkep"].folder == "production",
      contains(local.projects["netp"].apis, "container.googleapis.com"),
      !contains(local.projects["netn"].apis, "container.googleapis.com"),
      jsonencode(keys(module.node_accounts)) == jsonencode(["prod"]),
      local.projects["bkup"].critical && local.projects["bkup"].folder == "security",
      length(google_workload_identity_service_agent.backup) == 1,
    ])
    error_message = "A cluster needs its project, its node account and the API in its network project, only where it is built."
  }

  assert {
    condition     = local.projects["kms"].folder == "security" && local.projects["kms"].critical
    error_message = "Configuration must not replace a foundation project."
  }

  assert {
    condition     = local.projects["shop"].owner == "shop-team" && local.projects["shop"].cost_center == "platform"
    error_message = "Labels must fall back to the customer's defaults."
  }
}

run "without_clusters" {
  command   = plan
  state_key = "without"
  variables {
    customer = {
      metadata = { customer_id = "customer-a" }
      spec = {
        organization = { organization_id = "123456789012", billing_account_id = "AAAAAA-BBBBBB-CCCCCC" }
        gke          = { enabled = false, environments = ["prod"] }
        security     = { vulnerability_scanning = true, image_repositories = {} }
        projects     = { id_suffix = "x1", cost_center = "platform", owner = "platform-team", additional = {} }
      }
    }
  }
  assert {
    condition     = length(local.projects) == 6 && length(module.node_accounts) == 0 && length(google_workload_identity_service_agent.backup) == 0
    error_message = "Clusters are optional."
  }
}

run "every_foundation_project_carries_its_role" {
  assert {
    condition = jsonencode(local.role_tags) == jsonencode({
      bkup = "backup", fin = "cost", gkep = "cluster", kms = "kms", logs = "logs", netn = "network", netp = "network", sec = "security"
    })
    error_message = "Each foundation project needs the tag that decides which roles may be granted there."
  }

  assert {
    condition     = !contains(keys(google_tags_tag_binding.role), "shop")
    error_message = "Customer projects must not carry a role tag, so that only read-only roles can be granted in them."
  }

  assert {
    condition     = toset(keys(google_project_default_service_accounts.disabled)) == toset(["gkep", "netp", "netn"]) && alltrue([for item in google_project_default_service_accounts.disabled : item.action == "DISABLE"])
    error_message = "The node account must be the only account that the gke deployer can act as."
  }
}

run "adopts_an_existing_customer_project" {
  command   = plan
  state_key = "adoption"

  override_resource {
    target = module.projects.google_project.this["shop"]
    values = { project_id = "legacy-shop-123", number = "999" }
  }

  variables {
    customer = {
      metadata = { customer_id = "customer-a" }
      spec = {
        organization = { organization_id = "123456789012", billing_account_id = "AAAAAA-BBBBBB-CCCCCC" }
        gke          = { enabled = false, environments = [] }
        security     = { vulnerability_scanning = false, image_repositories = {} }
        projects = {
          id_suffix   = "x1"
          cost_center = "platform"
          owner       = "platform-team"
          additional = {
            shop = { display_name = "Shop", folder = "production", environment = "prod", application = "shop", apis = [], existing_project_id = "legacy-shop-123" }
          }
        }
      }
    }
  }

  assert {
    condition     = module.projects.project_ids["shop"] == "legacy-shop-123" && local.projects["shop"].existing == "legacy-shop-123"
    error_message = "An adopted project keeps its own ID. A new ID would replace it."
  }
}
