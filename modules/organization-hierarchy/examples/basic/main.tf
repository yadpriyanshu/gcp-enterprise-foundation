module "organization_hierarchy" {
  source = "../.."

  organization_id = "123456789012"
  folders = {
    production = { display_name = "Production" }
    payments   = { display_name = "Payments", parent = "production" }
  }
}
