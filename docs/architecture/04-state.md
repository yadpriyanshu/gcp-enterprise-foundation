# Terraform state architecture

**Status:** storage and bootstrap are implemented and unit tested offline. Nothing has run against GCP.

## Storage layout

Each customer owns five buckets in its own state project.

| Bucket | Contents | Written by | Protection |
|---|---|---|---|
| Bootstrap state | Bootstrap root only | Customer break-glass admin | No pipeline access at all |
| Foundation state | One prefix per root | That root's apply account | Versioning, soft delete, no public access |
| Plans | Saved plans and digests | Plan accounts | Lifecycle deletion, proposed 7 days |
| Records | Deployment, scan and verification records | Apply accounts, and the verifier for scans and verifications | Retention policy, 365 days by default |
| Interfaces | Interface files | Apply accounts | Versioning |

```text
foundation state bucket
  hierarchy/   org-policy/   projects/   iam/   audit-kms/
  networking/prod/   networking/nonprod/
  security/   monitoring/   finops/
  gke/prod/   gke/nonprod/   backup/
```

**Why five buckets:** each has a different set of writers and a different lifetime. Interface files were first planned to share the records bucket. That cannot work: the retention policy that protects records would also stop an interface file from being updated.

**Why these roots:** a root is the unit that can be broken by one bad apply. Production and non-production networks are separate, as is each cluster. If a customer grows to many projects, `projects` splits by folder.

## Access

| Identity | Foundation state | Plans | Records | Interfaces |
|---|---|---|---|---|
| Plan account | Read own prefix | Write own prefix | None | Read all |
| Apply account | Read and write own prefix | Read own prefix | Create own | Read all, write own |
| Verifier | None | None | Read all, create scan records | Read all |
| Customer auditor | None by default | None | Read | Read |
| Platform staff | None by default | None | None by default | None by default |

Prefix access is planned through Cloud Storage managed folders. The Terraform backend also lists objects, so M1 must prove that listing works without exposing other prefixes. If it does not, the fallback is one bucket per identity.

Plan accounts run with locking off, since taking a lock needs write access. This is safe because Terraform rejects a saved plan if the state has changed since it was created.

The backend writes an empty state file the first time it opens a root, which a read-only account cannot do. Bootstrap therefore creates one per root, and a pipeline stops if the file is missing.

## Controls

- Uniform bucket-level access and public access prevention, also enforced by organization policy.
- Object versioning and 90-day soft delete on state, and a project lien against deletion. Soft delete is off for plans, so an expired plan is really gone.
- Native locking. The [GCS backend](https://developer.hashicorp.com/terraform/language/backend/gcs) supports it.
- One run at a time per customer and stage, using GitHub concurrency groups. GitHub keeps only the newest waiting run in a group, so a superseded run is reported as cancelled.
- Google-managed encryption by default. Customer-managed keys are optional, and that key must live in the **bootstrap** folder: the KMS project does not exist until stage 6. Losing the key means losing the state, so the option requires a key-recovery plan.
- Data Access audit logs for all services in both bootstrap projects, from the first day.

## Saved plans

HashiCorp states that saved plan files hold sensitive values in cleartext ([source](https://developer.hashicorp.com/terraform/cli/commands/plan)). Therefore:

- plans and plan JSON never become GitHub artifacts or log output;
- GitHub receives action counts, resource addresses and the SHA-256 digest;
- reviewers who need attribute-level detail read it in the customer's bucket with time-limited access;
- a plan expires after 24 hours and can be used once.

**Credential trap:** a plan can carry provider and backend settings with it. If the plan account is named inside Terraform configuration, apply may try to reuse it. Identity comes only from the job environment. Offline tests confirm that the token is in neither the plan, the manifest nor the working files; a live run must confirm the rest.

## Interfaces between roots

A downstream root needs a few identifiers, but reading another root's state exposes everything in it. Each root publishes a versioned file instead:

```json
{
  "schema_version": "1.0",
  "customer_id": "customer-a",
  "root": "networking/prod",
  "deployment_id": "example-id",
  "commit": "<sha>",
  "published_at": "<timestamp>",
  "outputs": { "network_id": "...", "subnet_ids": { "app": "..." } }
}
```

Files contain identifiers only, never secrets, and are validated against a schema by both producer and consumer.

## Bootstrap

Run once by a customer administrator from a trusted workstation or Cloud Shell, with short-lived credentials.

1. Run read-only discovery and resolve conflicts.
2. Create the bootstrap folder, the state project and the identity project.
3. Create the five buckets and their controls.
4. Create the federation pool, provider and deployment accounts. Grant organization-level access only to the `organization` and `iam` accounts.
5. Migrate the local bootstrap state into its bucket. Verify it, then securely remove the local copy.
6. Prove that the pipeline can read its own state and cannot read bootstrap state.
7. Remove the administrator's temporary roles.

Terraform tracks what already exists, so the process can be restarted. The commands are in [bootstrap/README.md](../../bootstrap/README.md).

## Migration, import and recovery

- **Import:** use Terraform `import` blocks, so an import is a reviewed plan. A plan that would replace an adopted project is blocked by policy.
- **Moves within a root:** use `moved` blocks.
- **Moves between roots:** back up both states, freeze both stages, use `removed` and `import` blocks, and require an empty plan on both sides.
- **Corrupt or lost state:** freeze the stage, restore a previous object version, and require a reviewed plan before any apply.
- **State that cannot be restored:** rebuild it with import blocks from Cloud Asset Inventory.

The full runbook is written in M1 and counts as validated only when DR-01 has been run.
