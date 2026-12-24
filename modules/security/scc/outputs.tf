output "topic_id" {
  description = "Topic that receives findings."
  value       = google_pubsub_topic.findings.id
}

output "notification_id" {
  description = "Notification that fills the topic."
  value       = google_scc_v2_organization_notification_config.this.name
}
