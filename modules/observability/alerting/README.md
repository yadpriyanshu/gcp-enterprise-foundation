# alerting

Emails people when something in the audit logs or metrics needs attention.

- **Inputs:** `project_id`, `monitored_projects`, `log_bucket`, `emails`, `log_alerts`, `metric_alerts` and `labels`.
- **Outputs:** `alert_policy_ids` and `log_metric_names`.
- **Log alerts:** one matching entry in the log bucket is enough, whichever project wrote it. Alerts are separate for each person or account. With `silence` set, an alert fires instead when no entry has matched for that long.
- **Metric alerts:** fire above zero or, with `silence` set, when data stops. Google notices silence only after data has arrived at least once. `reducer = "REDUCE_COUNT"` counts measurements instead of adding their values, and `group_by` watches each group separately.
- **Every alert says what to do.** The email holds the instructions and the log search, so it works without access to this repository.
- **Repeats:** an open alert sends no second email. It closes after 30 minutes without new events.
- **Permanent:** Terraform cannot delete alerts or their metrics. Addresses can change.
- **First apply:** Google may not know a new metric for up to 10 minutes and then refuses its alert. Run the stage again.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
