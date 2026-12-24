module "state_backend" {
  source = "../.."

  project_id         = "example-state"
  location           = "asia-south1"
  secondary_location = "asia-south2"
  verifier           = "serviceAccount:verifier@example-identity.iam.gserviceaccount.com"

  labels = {
    customer_id = "example"
    environment = "bootstrap"
    application = "foundation"
    cost_center = "platform"
    owner       = "platform-team"
  }

  interface_readers = {
    "networking plan"  = "serviceAccount:plan@example-identity.iam.gserviceaccount.com"
    "networking apply" = "serviceAccount:apply@example-identity.iam.gserviceaccount.com"
  }

  roots = {
    "networking/prod" = {
      plan_member  = "serviceAccount:plan@example-identity.iam.gserviceaccount.com"
      apply_member = "serviceAccount:apply@example-identity.iam.gserviceaccount.com"
    }
  }
}
