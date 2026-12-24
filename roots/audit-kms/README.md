# audit-kms

Stage 6. Collects the organization's audit logs in one protected place and creates the encryption keys for later stages. The `security` account runs it.

## Audit logs

An organization sink copies every audit log entry, from all current and future projects, into the `audit` log bucket in the audit logging project.

| What is recorded | Where it is switched on |
|---|---|
| Administrative changes and system events | Always on in GCP |
| Reads of configuration in every service | [Bootstrap](../../bootstrap/README.md) |
| Every use of identities, encryption keys and secrets | Bootstrap |
| Reads and writes of ordinary data, such as storage objects | **Not recorded**, because the volume could be expensive |

Entries are kept for 400 days. The customer can choose 365 to 3650 in `customer.yaml`:

```yaml
spec:
  audit_logs:
    retention_days: 730
    lock_retention: true
```

> **Warning:** `lock_retention` can never be undone, by the customer, the platform team or a pipeline. Afterwards the bucket cannot be deleted and its retention cannot change, so set the final `retention_days` first. It is off by default.

Without the lock, the `security` account can shorten retention, down to the 365 days that the policy check allows.

Auditors and security admins can read these logs when their groups are named in `customer.yaml`.

## Keys

Key ring `foundation` in the primary region, with three keys that rotate every 90 days:

| Key | For |
|---|---|
| `data` | Storage and BigQuery data classed as confidential or restricted |
| `gke` | Kubernetes secrets |
| `backup` | Cluster backups |

Only Google's own accounts can use a key, once [clusters](../gke/README.md) are configured: its cluster accounts use `gke` and `backup`, and its backup account uses `backup`. **Nothing can use `data` yet.**

When backups go to another region, a second key ring there holds their `backup` key, and that is the one published. Otherwise losing the primary region would make the backups unreadable. **Whoever disables this key makes every backup unusable.**

 Every key version adds a small monthly charge.

## What cannot be weakened

The policy check blocks a plan that narrows the filter, adds an exclusion, disables the sink, sends logs elsewhere, keeps them for less than 365 days, or deletes the sink, bucket or keys. No exception is possible. Bootstrap also denies every deployment account deleting sinks, log buckets, logs and keys, and using the keys.

Changing `regions.primary` after this stage is blocked, because it would replace the bucket and keys.

## If the apply fails

- **"another account than the one that was given access":** Google writes with an account the design did not expect. Logs are not reaching the bucket. Report it to the platform team, because the `iam` root must grant the new account.
- **Permission error on the sink:** a customer administrator has not applied the current bootstrap.

**Publishes:** `audit_bucket_id`, `audit_sink_id`, `key_ids`.

**Status:** tested through the full pipeline against a local imitation of Google's API. Not run against GCP. No real log entry has been collected.
