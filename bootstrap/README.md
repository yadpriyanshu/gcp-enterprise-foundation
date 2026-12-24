# Bootstrap

Creates what every later pipeline depends on: the bootstrap folder, two protected projects, five storage buckets with an empty state file for each root, GitHub federation, 19 deployment accounts, the `foundation-role` tag that limits where they may grant access, and the organization's default log location.

**Status:** unit tested with mocks and planned offline. **Never applied to a real organization.** Use a test organization first.

## Who runs it

A customer administrator, once, from a trusted workstation or Cloud Shell. No pipeline can run it or read its state, because it defines what pipelines may do.

## Before you start

- An existing GCP organization and an open billing account.
- Temporary organization-level roles to create folders and projects, set IAM and create deny policies on the organization, plus Billing Account User. The exact minimum is still to be verified in a test organization.
- `bootstrap.tfvars` from the customer repository, which [registration](../docs/runbooks/customer-onboarding.md) wrote. Copy it here as `terraform.tfvars`, which Git ignores, and compare it with `customer.yaml`. Check these values in particular:
  - `framework_refs`: the framework commits or release tags whose workflows may deploy. Only workflows from these exact versions are trusted. When upgrading, add the new release, apply, move the customer repository to it, then remove the old one and apply again.
  - `secondary_region`: state is kept in `region` and this region together. It must be on the same continent.
  - `lock_retention`: `true` locks the retention of deployment records for good. Use `false` only in a test organization.
- The GitHub IDs in it, read independently. They decide who may deploy, so do not take them on trust:

```bash
gh api repos/ORG/foundation-CUSTOMER --jq '.id, .owner.id'
```

- The organization's current audit log settings, under **IAM & Admin > Audit Logs**. Bootstrap replaces them for all services, IAM, Cloud KMS, Secret Manager and Security Token Service. If the customer records more than [main.tf](main.tf) sets, add it there first, or it will be switched off.
- Agreement on cost: Data Access logs are charged by volume.

Sign in with short-lived credentials. Do not create a service account key.

```bash
gcloud auth application-default login
```

## Steps

1. Plan, and review the result. Pay most attention to `federation_condition`.

```bash
terraform init && terraform plan -out=bootstrap.tfplan
```

2. Check the plan against the policies.

```bash
terraform show -json bootstrap.tfplan > tfplan.json && ../scripts/check-plan.sh tfplan.json /path/to/customer.yaml
```

   **On the first run only, expect exactly 19 `IAM-PUBLIC` findings,** all on `google_service_account_iam_member.federated`. Those identities contain a project number that does not exist yet, and an unknown value is never treated as compliant. Stop if anything else is reported.

3. Apply the plan you reviewed.

```bash
terraform apply bootstrap.tfplan
```

4. Move the state into its bucket. Rename `backend.tf.example` to `backend.tf`, then:

```bash
terraform init -migrate-state -backend-config="bucket=BOOTSTRAP_STATE_BUCKET"
```

5. Plan again. It must report no changes, and the policy check must now report no findings.
6. Save the names the workflows need, and commit the file to the customer repository through a pull request. It holds no secrets.

```bash
terraform output -raw pipeline_config > /path/to/customer-repo/pipeline.yaml
```

7. Delete the local `terraform.tfstate*`, `bootstrap.tfplan` and `tfplan.json`. Plans and state contain sensitive values.
8. Remove your temporary roles. Google also made you Owner of both new projects and Folder Admin of the bootstrap folder; remove those too. Many organizations let the whole domain create projects: remove that as well, or the first scan will report it. Then sign out.

```bash
gcloud auth application-default revoke
```

## If it stops part way

Fix the cause and repeat from step 1. Terraform keeps what succeeded. A permission error just after an account or API was created is often a delay, so wait a few minutes first. Do not use `terraform destroy`.

## If a state file goes missing

Pipelines stop instead of planning from nothing. **Restore the object's earlier version first.** Do not run bootstrap to recreate it: that would create an empty state, and the next plan would try to build everything again.

## What protects it

- Deletion protection on the folder, both projects and all buckets, plus a lien on each project. Terraform also refuses to destroy deny policies, custom roles, liens, audit settings, the tag and the deployment accounts.
- State buckets in two regions of one continent, with turbo replication, and old state versions archived after a year instead of kept forever.
- A plan account and an apply account for each of the nine functions, including one for organization policies alone. A plan job can use only its own function's plan account, because each has its own GitHub environment.
- Federation trusts only the reusable workflows of the framework versions in `framework_refs`, not any workflow of the framework.
- A deny policy that stops every deployment account, not only the powerful ones, from changing state storage, federation or deployment accounts, and from deleting or disabling a deployment account.
- Permission for the security pipeline to publish security findings of the whole organization, without deleting that setting.
- Permission for the observability pipeline to count log entries and to see the metrics of other projects, without deleting anything.
- A role for the scan that can only search the organization's resources and access.
- Two roles for the backup pipeline that can neither delete backups nor restore them.
- Permission for the organization deployer to ask Google to create its backup account.
- Two roles that cover budgets only. The billing administrator grants them on the billing account, as the [finops root](../roots/finops/README.md) describes.
- An organization-wide deny policy that stops the organization deployer from changing access to, moving or deleting any folder or project, including those it creates. It also cannot unlink billing or turn off APIs.
- Only the `gke` deployer may run something as another service account. It needs that to build cluster nodes.
- The IAM deployer can grant only the roles in [grantable_roles.yaml](../baselines/grantable_roles.yaml), and each list only where it belongs: on folders, on any project for read-only roles, and on the project whose `foundation-role` tag matches for the rest. Key administration therefore works only in the key project, and log writing only in the log project. Apply bootstrap again whenever a framework release changes that file.
- Only the organization deployer can attach the `foundation-role` tag, and no deployment account can change or remove the tag or its values.
- The organization deployer cannot build clusters, change log buckets or sinks, firewalls, backup plans, keys, or access to secrets, buckets, topics and image repositories. Those belong to other functions.
- The backup deployer's roles apply only to projects tagged for backups or clusters.
- Deny rules stop all 19 deployment accounts from reading secrets, using, disabling or destroying encryption keys, creating service account keys, reading or deleting BigQuery data, deleting or restoring cluster backups, and deleting logs, log sinks or alerts.
- New log buckets of the organization are created in `region` by default.
- Data Access logs record configuration reads in every project, and every use of identities, keys and secrets. Projects cannot switch this off.
- The security deployer can create and change log sinks on the organization, but not delete them.

These GCP behaviours are **not yet proven** and must be tested with requests that should fail. The tag conditions in particular depend on Google evaluating `resource.matchTag` for `setIamPolicy` on a project, which must be confirmed in a test organization before production.

## Cutting off the platform team

The customer can end all pipeline access at once by disabling the `github` provider in the `github` workload identity pool. Tokens already issued work until they expire.
