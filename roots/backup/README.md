# backup

Stage 12. Backs up every cluster to a separate project. The `backup` account runs it. It is skipped when no cluster is configured.

**A backup plan does not prove that anything can be restored.** Rehearse with the [recovery runbook](../../docs/runbooks/gke-recovery.md) before relying on it.

## Configuration

```yaml
spec:
  backup:
    profile: STANDARD
    cross_region: true
    location: asia-south2
    retention_days: 30
    delete_lock_days: 7
```

| Profile | Work that may be lost | Longest retention | Other region |
|---|---|---|---|
| `STANDARD` | 24 hours | 360 days | Optional |
| `BUSINESS` | 4 hours | 60 days | Required |
| `CRITICAL` | 1 hour | 15 days | Required |

- **These are targets.** Google schedules backups to meet them and tries again after a failure, but skips them while it upgrades a cluster. No recovery time has been measured.
- **Retention is limited** because Google keeps at most 360 backups per plan at the target interval.
- **`location` is permanent.** It is required with `cross_region`, and must be another region from `regions.allowed`. Backups cannot move later, and `cross_region` cannot be changed after the first deployment.
- **`delete_lock_days`** defaults to 7. Before that age nobody can delete a backup, administrators included. A longer lock protects better and costs more. A new value applies to new backups.
- Lowering `profile` to `STANDARD` is blocked at the monitoring stage, because it would remove an alert. A customer administrator must remove that alert first.

## Who can do what

| Who | Can | Cannot |
|---|---|---|
| This pipeline | Create and change plans and channels | Delete backups or plans, or restore |
| `recovery_admins` | See backups and restore them into a cluster | Delete backups |
| Organization administrators | Everything | Delete a locked backup |

**Restoring reveals and can overwrite everything in a cluster, including its secrets.** Treat `recovery_admins` like cluster administrators.

The pipeline's role covers the whole organization, because the access list for cluster projects is full. A stolen account could pause plans or shorten retention for new backups. It could also create a channel to another project, but not give that project's accounts access to a cluster.

## Alerts

- A backup failed.
- No backup of a cluster has succeeded for about 4 hours (`BUSINESS`) or 2 hours (`CRITICAL`). Google cannot watch for silence longer than about a day, so `STANDARD` has no such alert. Check it weekly.
- Someone deleted a backup or a plan.

A plan that has never produced a backup may raise no silence alert. Check for a first backup after each deployment.

## What it does not cover

- **Data outside the cluster's persistent disks:** databases, buckets, file shares and images.
- **Applications that need to pause before a copy.** Volume copies are taken while they run. Each stateful application must say how it recovers.
- **Rebuilding a cluster in another region.** Backups are there, but networks and clusters are built only in the primary region.
- Volumes encrypted with a customer's own key need extra access, which nothing gives yet.

## If the apply fails

- **An account does not exist, or a key cannot be used:** Google may need a few minutes after stages 4 to 6. Start a new run.
- **No channel to the backup project:** start a new run. The channel is created first and is then found.

**Publishes:** `backup_plan_ids`, by environment.

**Status:** tested through the full pipeline against a local imitation of Google's API. Not run against GCP. No backup has been made and nothing has been restored.
