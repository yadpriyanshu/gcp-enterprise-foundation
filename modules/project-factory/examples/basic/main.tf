module "projects" {
  source = "../.."

  billing_account_id = "AAAAAA-BBBBBB-CCCCCC"
  projects = {
    logs = {
      project_id = "example-logs-x1"
      name       = "Audit logging"
      folder_id  = "123456789012"
      apis       = ["logging.googleapis.com"]
      labels     = { environment = "shared" }
      critical   = true
    }
  }
}
