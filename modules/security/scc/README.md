# scc

Publishes serious security findings of the whole organization to a topic.

- **Inputs:** `organization_id`, `project_id`, `name`, `regions` and `labels`.
- **Outputs:** `topic_id` and `notification_id`.
- **Included:** active findings of high or critical severity.
- **Needs:** Security Command Center must already be active. Google offers that only in its console.
- **Kept for 7 days:** the topic holds findings, so a subscriber added later can replay them. The `alerting` module can email people when something arrives.
- **Permanent:** Terraform cannot delete the topic or the notification.
- **Access:** Google gives its own notification account access to the topic. If domain restriction blocks that, this step fails.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
