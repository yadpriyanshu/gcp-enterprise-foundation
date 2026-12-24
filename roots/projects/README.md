# projects

Stage 4. Creates the projects that later stages build in, and links them to the customer's own billing account. The `organization` account runs it.

| Key | Project | Folder |
|---|---|---|
| `logs` | Audit logging | Security |
| `sec` | Security operations | Security |
| `fin` | Cost reporting | Security |
| `kms` | Key management | Security |
| `netp` | Production network | Networking |
| `netn` | Non-production network | Networking |
| `gkep` | Production cluster, only if configured | Production |
| `gken` | Non-production cluster, only if configured | Non-production |
| `bkup` | Backups of clusters, only if there are any | Security |

A cluster project also gets the account for its nodes, `gke-nodes`, so that later stages can prepare its access. For the backup project, this stage asks Google to create its backup account, because later stages must give it access before the first backup.

Each ID is `<customer_id>-<key>-<id_suffix>`. The ID is permanent.

## Before the first deployment

The customer owns the billing account. Its billing administrator gives the pipeline permission to link projects to that one account:

```bash
gcloud billing accounts add-iam-policy-binding BILLING_ACCOUNT_ID --member="serviceAccount:tf-apply-organization@IDENTITY_PROJECT_ID.iam.gserviceaccount.com" --role="roles/billing.user"
```

This role does not show costs or payment details ([source](https://docs.cloud.google.com/billing/docs/how-to/billing-access)). Without it, the apply stops before creating anything.

GCP limits how many projects an account may create. Check the quota first.

## After the first deployment

Google makes whoever creates a project its **Owner**, and pipelines must not be Owner. Deny rules already stop this account from granting access, creating keys, or moving or deleting projects. It could still read or change what is inside. After each run that adds a project, a customer administrator checks for the grant and removes it:

```bash
gcloud projects remove-iam-policy-binding PROJECT_ID --member="serviceAccount:tf-apply-organization@IDENTITY_PROJECT_ID.iam.gserviceaccount.com" --role="roles/owner"
```

The pipeline does not need it afterwards. It uses a narrow role that bootstrap creates.

## Configuration

`id_suffix`, `cost_center` and `owner` are required. Use the same suffix as in bootstrap. Additional projects are optional:

```yaml
spec:
  projects:
    id_suffix: x1
    cost_center: platform
    owner: platform-team
    additional:
      shop:
        display_name: Web shop
        folder: production
        environment: prod
        application: shop
        apis: [run.googleapis.com]
```

`folder` is a folder key from the [hierarchy](../hierarchy/README.md). `cost_center` and `owner` can be set per project.

**Publishes:** `project_ids` and `project_numbers`, by key.

## Recovery

If GCP creates a project but cannot link billing, Terraform marks the project as damaged and wants to replace it. The next run is blocked, so nothing is lost. After fixing the billing problem, someone with approved access to the state must run `terraform untaint` on that project.

Existing projects cannot be adopted yet.

**Status:** tested through the full pipeline against a local imitation of Google's APIs. Not run against GCP.
