# monitoring

Stage 9. Emails the customer when the audit logs or security findings need attention, and builds one overview dashboard. The `observability` account runs it in the audit logging project.

## Alerts

| Alert | Fires when | Severity |
|---|---|---|
| Organization access changed | Someone changes access to the whole organization, or a deny or access-boundary policy | Critical |
| Audit logging or alerting changed | A log sink, exclusion or bucket, or an alert, changes or is silenced | Critical |
| Deployment credentials changed | Federation, service account keys, or access to deployment accounts and state change | Critical |
| Organization policy changed | Any organization policy changes | Critical |
| Critical resource deleted | A project, folder, key version, central secret, state bucket, cluster backup or backup plan is deleted | Critical |
| Something was made public | A resource is opened to everyone | Critical |
| Emergency account used | A configured emergency account does anything in GCP | Critical |
| New serious security findings | Security Command Center publishes a high or critical finding | Critical |
| Audit logs stopped arriving | Nothing reaches the audit bucket for almost a day | Critical |
| Drift or a compliance problem was found | A [scan](../../docs/runbooks/drift.md) found something | Error |
| A scan could not check everything | Part of a scan failed | Warning |
| Drift and compliance scans stopped | No scan has finished for almost a day | Error |
| Cluster backup failed | A backup fails, if there are clusters | Error |
| Cluster backups stopped | No backup of a cluster succeeds for about 4 hours (`BUSINESS`) or 2 hours (`CRITICAL`) | Critical |
| A person changed the foundation | A person, not a pipeline, changes a foundation project, folder or the organization | Warning |

Except for findings, missing audit logs and backups, all are defined in [alerts.yaml](../../baselines/alerts.yaml). They read the audit bucket, so they cover every project, including new ones. Each email says what to do. Those based on audit logs also say who acted and how to find the entries.

**Approved deployments raise alerts too,** for example when the `org-policy` stage changes a policy. Compare the time with the deployment record.

## Configuration

```yaml
spec:
  monitoring:
    alert_emails: [cloud-alerts@example.com, security-oncall@example.com]
  access:
    groups: {}
    break_glass_accounts: [emergency-1@example.com, emergency-2@example.com]
```

- `alert_emails` is required, with 1 to 16 addresses. Use at least two that do not depend on the same mail system. **A Google group must accept mail from `alerting-noreply@google.com`**, or its members get nothing.
- `break_glass_accounts` is optional. Without it there is no alert on emergency accounts. Accounts can change later, but the list cannot be emptied again.

Send a test notification to every address after the first apply. Terraform cannot tell whether an email arrives.

## Before the first apply

A customer that ran an earlier version adds `spec.monitoring` to `customer.yaml`, then applies bootstrap again. It holds a new role for this stage.

**Backup alerts** are created before the first backup. Google may not know their metrics by then, and may refuse the alert until it does. This is untested.

**If the apply says "Cannot find metric":** Google can need up to 10 minutes to recognize a new metric. Run the stage again.

## What cannot be weakened

The policy check blocks an alert with another filter, another kind of condition, a higher threshold or no recipient, and an address that is not in `customer.yaml`. Pipelines cannot delete an alert. People in the `observability_admins` group can, which raises an alert as well.

## What it does not cover

- An alert takes minutes, not seconds. Someone with full control could switch alerts off first.
- Google does not log token exchanges that fail because of a wrong token, so rejected attempts from other repositories raise no alert.
- Sign-ins to Google accounts are recorded in Google Workspace, not here.
- Public access is noticed for changes made through IAM policies. BigQuery datasets and firewall rules work differently and are not covered.
- Operational logs stay in each project for Google's default period. There is no central copy, uptime check or service-level objective.

**Cost:** Google plans to charge for alerts from September 2027 at the earliest ([pricing](https://cloud.google.com/products/observability/pricing)).

**Publishes:** `alert_policy_ids`, `dashboard_ids`.

**Status:** tested through the full pipeline against a local imitation of Google's API. Not run against GCP. No alert has fired and no email has been sent.
