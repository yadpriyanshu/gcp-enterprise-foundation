# state-backend

Creates five buckets for Terraform state, saved plans, deployment records and interface files, with access separated by root.

| Bucket | Plan account | Apply account |
|---|---|---|
| `bootstrap-state` | None | None |
| `state` | Read own folder | Read and write own folder |
| `plans` | Create in own folder | Read own folder |
| `records` | None | Create in own folder |
| `interfaces` | Read all | Read all, write own folder |

The `verifier` account reads all records and interfaces, and can add files to the `scans` folder of the records bucket. It cannot change or delete them.

Each root also gets an empty state file. Terraform would otherwise try to create it during the first plan, which read-only plan accounts cannot do.

- **Inputs:** `project_id`, `location`, `labels`, `roots`, `interface_readers`, `verifier`, and optional `secondary_location`, `turbo_replication`, `kms_key_id`, `plan_retention_days` (default 1), `record_retention_days`, `lock_record_retention` and `noncurrent_version_days`.
- **Outputs:** `bucket_names`.
- **Security:** public access is blocked, ACLs are off and plan and apply identities must differ. Expired plans are not recoverable. The caller must enable Data Access audit logs on the project, as [bootstrap](../../bootstrap/main.tf) does.
- **Customer-managed key:** the Cloud Storage service agent must be able to use it first. Losing the key loses the state.
- **Regions:** with `secondary_location`, every bucket is a configurable dual-region inside one multi-region, with turbo replication (15-minute RPO). State then survives the loss of either region without leaving the jurisdiction.
- **Versions:** old versions of state and interface files are deleted after `noncurrent_version_days` (default 365), but the newest 50 are always kept.
- **Recovery:** restore an earlier object version, then require a reviewed plan before any apply.
- **To verify:** whether Terraform's backend can list objects with folder-level access only.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested with mocks; not deployed.
