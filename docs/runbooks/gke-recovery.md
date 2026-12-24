# Restore a cluster from backup

> **Never rehearsed.** The commands come from Google's documentation ([plan](https://docs.cloud.google.com/kubernetes-engine/docs/add-on/backup-for-gke/how-to/restore-plan), [restore](https://docs.cloud.google.com/kubernetes-engine/docs/add-on/backup-for-gke/how-to/restore)). Try them in non-production first.

**Who:** a member of `recovery_admins`, with approval from the application's owner.

## Before you start

1. Stop whatever caused the damage. Otherwise it damages the restored data too.
2. Choose the newest backup from before the damage.
3. Check the target cluster's version. It must be the same as when the backup was made, or up to three minor versions newer.
4. Make sure the images still exist and their sources are still allowed.
5. If the cluster itself is gone, rebuild it with the `gke` stage first. That may need a customer administrator, because pipelines may not replace a cluster.

`CUSTOMER`, `SUFFIX`, `BACKUP_REGION` and `CLUSTER_REGION` below come from `customer.yaml`. The examples restore the `prod` cluster.

## 1. Find a backup

```bash
gcloud beta container backup-restore backups list --project=CUSTOMER-bkup-SUFFIX --location=BACKUP_REGION --backup-plan=prod
```

## 2. Create a restore plan

It belongs to the cluster's project and region.

To bring back one damaged namespace. **This deletes what is in the namespace now:**

```bash
gcloud beta container backup-restore restore-plans create RESTORE_PLAN --project=CUSTOMER-gkep-SUFFIX --location=CLUSTER_REGION --backup-plan=projects/CUSTOMER-bkup-SUFFIX/locations/BACKUP_REGION/backupPlans/prod --cluster=projects/CUSTOMER-gkep-SUFFIX/locations/CLUSTER_REGION/clusters/prod --namespaced-resource-restore-mode=delete-and-restore --selected-namespaces=NAMESPACE --cluster-resource-conflict-policy=use-existing-version --cluster-resource-scope-no-group-kinds --volume-data-restore-policy=restore-volume-data-from-backup
```

To fill an empty cluster. It stops if something is already there:

```bash
gcloud beta container backup-restore restore-plans create RESTORE_PLAN --project=CUSTOMER-gkep-SUFFIX --location=CLUSTER_REGION --backup-plan=projects/CUSTOMER-bkup-SUFFIX/locations/BACKUP_REGION/backupPlans/prod --cluster=projects/CUSTOMER-gkep-SUFFIX/locations/CLUSTER_REGION/clusters/prod --namespaced-resource-restore-mode=fail-on-conflict --all-namespaces --cluster-resource-conflict-policy=use-existing-version --cluster-resource-scope-all-group-kinds --volume-data-restore-policy=restore-volume-data-from-backup
```

## 3. Restore

```bash
gcloud beta container backup-restore restores create RESTORE --project=CUSTOMER-gkep-SUFFIX --location=CLUSTER_REGION --restore-plan=RESTORE_PLAN --backup=projects/CUSTOMER-bkup-SUFFIX/locations/BACKUP_REGION/backupPlans/prod/backups/BACKUP
```

```bash
gcloud beta container backup-restore restores describe RESTORE --project=CUSTOMER-gkep-SUFFIX --location=CLUSTER_REGION --restore-plan=RESTORE_PLAN
```

## 4. Check the data, not only the pods

A finished restore means that Kubernetes objects exist again. It does not mean the application works.

- [ ] Pods are running and volumes are attached.
- [ ] The application's owner compared known records with an outside source.
- [ ] The newest record's time is noted. The gap to the incident is the work that was lost.
- [ ] Databases ran their own recovery and consistency check.
- [ ] Connections to services outside the cluster work.
- [ ] Secrets that may have leaked, or that changed since the backup, are replaced.

## 5. Afterwards

- Record when the restore began, when the application worked again, and how much work was lost.
- Delete the restore plan, so that nobody runs it by accident.
- Confirm that a new backup succeeds.

## If access is refused

Google's accounts may lack access, or the channel may be missing. Look at the [iam](../../roots/iam/README.md) and [backup](../../roots/backup/README.md) stages before changing anything by hand.
