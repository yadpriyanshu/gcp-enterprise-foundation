module "organization_policies" {
  source = "../.."

  organization_id = "123456789012"
  policies = {
    "storage.publicAccessPrevention" = { enforce = true }
    "compute.vmExternalIpAccess"     = { deny_all = true }
    "gcp.resourceLocations"          = { allowed_values = ["in:asia-south1-locations"] }
  }
}
