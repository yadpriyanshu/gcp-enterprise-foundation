# log-sinks

Copies selected log entries from every project in an organization into one log bucket.

- **Inputs:** `organization_id`, `project_id`, `location`, `name`, `description`, `filter`, `retention_days`, `locked` and `writer_identity`.
- **Outputs:** `bucket_id`, `sink_id`.
- **Coverage:** all current and future projects. Projects also keep their own logs.
- **Needs first:** `writer_identity` must already hold Logs Writer and Logs Bucket Writer on the project. If Google writes with another account, the apply fails instead of losing logs silently.
- **Protected from:** deletion by Terraform. Name and region are permanent.
- **`locked` can never be undone,** by anyone. A locked bucket cannot be changed or deleted until its entries expire.
- **Encryption:** Google-managed. A customer-managed key cannot be removed from a log bucket later, and losing it would make the logs unreadable.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
