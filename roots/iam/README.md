# iam

Stage 5. Gives later deployment accounts and the customer's groups their access. The `iam` account runs it.

## Deployment accounts

| Function | Where | Apply account | Plan account |
|---|---|---|---|
| `networking` | Networking folder | Compute Network Admin, Compute Security Admin, Compute Shared VPC Admin, DNS Administrator | Compute Viewer, DNS Reader, Security Reviewer |
| `networking` | Production and Non-production folders | Compute Shared VPC Admin | Compute Viewer |
| `security` | Key management project | Cloud KMS Admin | Cloud KMS Viewer, Security Reviewer |
| `security` | Audit logging project | Logs Configuration Writer | Logs Viewer, Security Reviewer |
| `security` | Security operations project | Secret Manager Admin, Artifact Registry Administrator, Pub/Sub Admin | Read-only versions, Security Reviewer |
| `observability` | Audit logging project | Monitoring Editor | Monitoring Viewer |
| `gke` | Each cluster project | Kubernetes Engine Cluster Admin, Compute Viewer, Service Account User | Kubernetes Engine Cluster Viewer, Compute Viewer |
| `security` | Each cluster project | Binary Authorization Policy Editor | Binary Authorization Policy Viewer |
| `finops` | Cost reporting project | BigQuery User, Monitoring NotificationChannel Editor | BigQuery Metadata Viewer, Monitoring NotificationChannel Viewer |

Google's own account that copies audit logs also gets Logs Writer and Logs Bucket Writer on the audit logging project. The [audit-kms root](../audit-kms/README.md) needs that in the next stage.

For each cluster, its nodes may write logs and metrics, and Google's own cluster account may use the shared network of its environment.

**Service Account User** lets the `gke` account build nodes that run as `gke-nodes`. GCP cannot limit that role to the cluster projects when it is granted, only the policy check does. Bootstrap therefore denies its use to every other deployment account.

`backup` gets its access from bootstrap, because it needs a role of its own that can neither delete backups nor restore them. For each cluster, this stage lets Google's backup accounts read the cluster, and store and return its backups. No deployment account may hold those roles.

Access to budgets is granted by the billing administrator, as the [finops root](../finops/README.md) describes.

## People

Optional. The customer creates the groups in its own directory and names them in `customer.yaml`:

```yaml
spec:
  access:
    groups:
      auditors: gcp-auditors@example.com
      network_admins: gcp-network-admins@example.com
```

| Group | Access |
|---|---|
| `auditors` | Security Reviewer on the five foundation folders, and all audit logs |
| `cluster_admins` | Kubernetes Engine Admin on each cluster project, which includes everything inside the clusters |
| `cost_viewers` | BigQuery Data Viewer and Job User on the cost reporting project |
| `network_admins` | Compute Viewer on the Networking folder |
| `observability_admins` | Monitoring Editor on the audit logging project |
| `platform_engineers` | Compute, log and monitoring viewer on the Non-production folder |
| `recovery_admins` | Seeing backups, and restoring them into each cluster. As powerful as `cluster_admins` |
| `security_admins` | Security Reviewer on the Security folder, and all audit logs |

Removing a group from the file removes its access. Organization administrators and billing viewers are managed by the customer, not here.

## Limits

[baselines/grantable_roles.yaml](../../baselines/grantable_roles.yaml) lists every role this account can grant, separately for folders and projects. It is enforced twice:

1. The policy check blocks a plan with another role, an unknown member, or any grant to the `organization` or `iam` accounts.
2. GCP refuses it, through a condition that bootstrap sets on the account.

GCP accepts at most 10 roles per condition ([source](https://docs.cloud.google.com/iam/docs/setting-limits-on-granting-roles)). The security operations, cost reporting, cluster, network and backup projects have lists of their own. GCP does not tie those lists to the projects, so only the policy check stops those roles from being granted elsewhere. **After a list changes, a customer administrator must apply bootstrap again.** Until then, GCP refuses the new roles and the apply fails.

This account cannot change access on the organization itself. Later stages that need organization-wide access must get it through bootstrap, as audit log collection does.

**Publishes:** `deployers`, the functions that now have access.

**Status:** tested through the full pipeline against a local imitation of Google's API that applies the same role limits. Not run against GCP.
