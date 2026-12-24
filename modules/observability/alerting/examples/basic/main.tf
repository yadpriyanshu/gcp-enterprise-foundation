module "alerting" {
  source = "../.."

  project_id         = "customer-a-logs-x1"
  monitored_projects = ["customer-a-sec-x1"]
  log_bucket         = "projects/customer-a-logs-x1/locations/asia-south1/buckets/audit"
  emails             = ["alerts@example.com"]
  labels             = { owner = "platform-team" }

  log_alerts = {
    key-destroyed = {
      title        = "Encryption key destroyed"
      severity     = "CRITICAL"
      filter       = "protoPayload.methodName=\"DestroyCryptoKeyVersion\""
      instructions = "Restore the key version before its destruction date."
    }
  }
}
