module "grants" {
  source = "../.."

  grants = {
    network-readers = {
      scope  = "folders/123456789012"
      role   = "roles/compute.viewer"
      member = "group:network-admins@example.com"
    }
  }
}
