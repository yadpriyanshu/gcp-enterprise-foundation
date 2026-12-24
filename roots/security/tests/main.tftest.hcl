mock_provider "google" {}

variables {
  customer = {
    metadata = { customer_id = "customer-a" }
    spec = {
      organization = { organization_id = "123456789012" }
      regions      = { primary = "asia-south1" }
      projects     = { cost_center = "platform", owner = "platform-team" }
      gke          = { enabled = true, environments = ["prod"], allowed_images = ["registry.example.com/base/*"] }
      access       = { groups = { security_admins = "sec@example.com" } }
      security = {
        scc_tier               = "standard"
        vulnerability_scanning = true
        secrets                = { pay = { readers = [{ project = "shop", account = "app" }] } }
        image_repositories     = { apps = { readers = [], writers = [{ project = "shop", account = "app" }] } }
      }
    }
  }
  interfaces = {
    projects    = { project_ids = { sec = "customer-a-sec-x1", gkep = "customer-a-gkep-x1", shop = "customer-a-shop-x1" } }
    "audit-kms" = { key_ids = { data = "projects/customer-a-kms-x1/locations/asia-south1/keyRings/foundation/cryptoKeys/data" } }
  }
}

run "builds_the_services" {
  assert {
    condition     = local.members["shop app"] == "serviceAccount:app@customer-a-shop-x1.iam.gserviceaccount.com"
    error_message = "Accounts must belong to the customer's own projects."
  }

  assert {
    condition     = length(module.findings) == 1 && output.image_repository_urls["apps"] == "asia-south1-docker.pkg.dev/customer-a-sec-x1/apps"
    error_message = "Expected findings and one repository."
  }
}

run "limits_images_of_clusters" {
  command = plan
  assert {
    condition     = jsonencode(local.clusters) == jsonencode({ gkep = "customer-a-gkep-x1" })
    error_message = "Every cluster project needs its image rules, and no other project."
  }
}

run "without_security_command_center" {
  state_key = "without"
  variables {
    customer = {
      metadata = { customer_id = "customer-a" }
      spec = {
        organization = { organization_id = "123456789012" }
        regions      = { primary = "asia-south1" }
        projects     = { cost_center = "platform", owner = "platform-team" }
        gke          = { enabled = false, environments = [], allowed_images = [] }
        access       = { groups = {} }
        security     = { scc_tier = "none", vulnerability_scanning = false, secrets = {}, image_repositories = {} }
      }
    }
  }
  assert {
    condition     = output.findings_topic_id == null && length(output.secret_ids) == 0
    error_message = "Nothing may be created that the customer did not ask for."
  }
}
