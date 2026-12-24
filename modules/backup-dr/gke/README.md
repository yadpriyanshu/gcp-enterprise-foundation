# backup-dr/gke

Backs up one cluster to another project, and prepares the way back.

- **Inputs:** `cluster_id`, `project_id` (holds the backups), `name`, `location`, `key_id`, `target_rpo_minutes`, `retention_days`, `delete_lock_days`, `labels`.
- **Output:** `backup_plan_id`.
- **Creates:** a backup plan, a channel that lets the cluster's project send backups, and a channel that lets them return to that project only.
- **Fixed on:** all namespaces, volumes and Kubernetes secrets; customer-managed encryption. A backup that might not restore fails instead of finishing with gaps.
- **Rejects:** backups in the cluster's own project, a key in another region, and more than 360 backups at the chosen interval, which is Google's limit.
- **Permanent:** the plan's name, region and cluster. Terraform refuses to delete or replace it.
- **Needs first:** the cluster's backup agent switched on, and access for two of Google's accounts, which the [iam](../../../roots/iam/README.md) and [audit-kms](../../../roots/audit-kms/README.md) roots give.
- **Creates no restore plan.** What to restore, and what to overwrite, depends on the incident. See the [runbook](../../../docs/runbooks/gke-recovery.md).
- **Channel destinations:** Google may answer with a project number instead of an ID. Terraform ignores that difference, and the policy check compares the ID.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
