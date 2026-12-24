module "audit" {
  source = "../.."

  organization_id = "123456789012"
  project_id      = "customer-a-logs-x1"
  location        = "asia-south1"
  name            = "audit"
  description     = "Audit logs of the whole organization."
  filter          = "logName:\"/logs/cloudaudit.googleapis.com%2F\""
  retention_days  = 400
  writer_identity = "serviceAccount:service-org-123456789012@gcp-sa-logging.iam.gserviceaccount.com"
}
