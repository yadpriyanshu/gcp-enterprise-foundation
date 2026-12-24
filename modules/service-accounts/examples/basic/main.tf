module "service_accounts" {
  source = "../.."

  project_id = "example-identity"
  accounts = {
    "tf-plan-networking" = { display_name = "Networking plan" }
  }
}
