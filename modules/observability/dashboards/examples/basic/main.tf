module "dashboards" {
  source = "../.."

  project_id = "customer-a-logs-x1"
  dashboards = {
    foundation = {
      title = "Foundation"
      charts = [{
        title    = "Audit log volume"
        filter   = "metric.type=\"logging.googleapis.com/billing/log_bucket_bytes_ingested\" AND resource.type=\"global\""
        group_by = ["metric.label.log_bucket_id"]
      }]
    }
  }
}
