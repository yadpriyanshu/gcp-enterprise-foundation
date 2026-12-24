# Deploy the landing zone

> **Never run for real.** Every part has been tested only offline: Terraform against mocks, and the pipeline against local imitations of Google Cloud and GitHub. Deploy to a **test organization** first, and work through [Prove it in a test organization](#7-prove-it-in-a-test-organization) before any production customer.

This runbook goes from an empty GitHub organization to a verified foundation in one customer's Google Cloud organization. It links to the detailed runbooks instead of repeating them.

**Who:**

- A **platform operator** owns the GitHub organization, the framework and the registry.
- A **customer administrator** has administrator rights in the customer's Google Cloud organization.
- **Reviewers** approve each deployment. They belong to `foundation-reviewers` or `security-reviewers`, and must be someone other than the author.

| Phase | Who | How often |
|---|---|---|
| [1. Tools](#1-tools) | Everyone | Once per workstation |
| [2. Replace the placeholders](#2-replace-the-placeholders) | Platform operator | Once, then once per customer |
| [3. Prepare GitHub](#3-prepare-github) | Platform operator | Once |
| [4. Register the customer](#4-register-the-customer) | Platform operator | Once per customer |
| [5. Bootstrap](#5-bootstrap) | Customer administrator | Once per customer |
| [6. Deploy the roots](#6-deploy-the-roots) | Operator and reviewers | Once per customer, then for every change |
| [7. Prove it in a test organization](#7-prove-it-in-a-test-organization) | Platform operator | Before the first production customer |

## 1. Tools

| Tool | Version | Used for |
|---|---|---|
| Terraform | 1.17.3, as in [bootstrap/versions.tf](../../bootstrap/versions.tf) | Bootstrap, on a workstation |
| `uv` | Any recent version | Runs `foundationctl` and the checks |
| `gh` | Any recent version, signed in with `repo`, `read:org` and `workflow` | Registration and GitHub settings |
| `gcloud` | Any recent version | Bootstrap and the manual steps |
| `make`, `git` | Any | The checks |

Check that the framework itself is sound before you use it:

```bash
make tools && make check
```

`make check` must exit with 0. It runs every Python, Terraform and policy test and all scanners, without credentials.

## 2. Replace the placeholders

The repository contains no organization names, IDs or email addresses that belong to anyone. Wherever one is needed, it contains a placeholder. This section lists every placeholder: who replaces it, when, and with what.

### 2.1 Replace these by hand, once

| File | Placeholder | Replace with |
|---|---|---|
| [.github/CODEOWNERS](../../.github/CODEOWNERS) | `@yadpriyanshu`, on every line | `@ORG/security-reviewers` for `/.github/`, `/baselines/`, `/bootstrap/`, `/policies/`, `/schemas/` and `/scripts/`, and `@ORG/foundation-reviewers` for `*`. Delete the comment on line 1. |
| [templates/registry-repo/.github/CODEOWNERS](../../templates/registry-repo/.github/CODEOWNERS) | `PLATFORM_GITHUB_ORG` | The GitHub organization, for example `acme-platform` |
| [templates/registry-repo/.github/workflows/validate.yml](../../templates/registry-repo/.github/workflows/validate.yml) | `PLATFORM_GITHUB_ORG`, `FRAMEWORK_COMMIT_SHA` | The GitHub organization, and the full 40-character commit of the reviewed framework release |
| [templates/registry-repo/.github/workflows/check-settings.yml](../../templates/registry-repo/.github/workflows/check-settings.yml) | `PLATFORM_GITHUB_ORG`, `FRAMEWORK_COMMIT_SHA` | The same two values |

Make the registry changes in the new registry repository, not in the framework: the framework keeps its templates generic. Find what is left:

```bash
grep -rn 'PLATFORM_GITHUB_ORG\|FRAMEWORK_COMMIT_SHA' .github/
```

The command must print nothing. Run it in the registry repository.

### 2.2 Replaced for you at registration: do not edit

`foundationctl customer register` copies [templates/customer-repo/](../../templates/customer-repo/) into each new customer repository and replaces these values:

| Placeholder | Where | Becomes |
|---|---|---|
| `PLATFORM_GITHUB_ORG` | `.github/CODEOWNERS` and every workflow | The `--owner` you pass |
| `FRAMEWORK_COMMIT_SHA` | Every workflow | The commit of the framework checkout you run it from |
| The scan schedule | `.github/workflows/scan.yml` | Times picked for this customer, so customers do not all scan together |
| All of `bootstrap.tfvars` | New file | Generated from `customer.yaml` and the new repository's GitHub IDs |

Leave the copies in [templates/](../../templates/) unchanged. A test checks that registration leaves no placeholder behind.

### 2.3 Fill in for each customer: `customer.yaml`

Copy [templates/customer-repo/customer.yaml](../../templates/customer-repo/customer.yaml), and keep it **outside** the framework repository. Every value in the template is a placeholder. [Customer configuration](../architecture/06-customer-configuration.md) and each root's README explain the fields.

| Field | Placeholder | Where the real value comes from |
|---|---|---|
| `metadata.customer_id` | `customer-a` | Choose it: lowercase, short and permanent. It becomes part of project IDs, the repository name and team names. |
| `metadata.customer_name` | `Customer A` | The customer's name, for people |
| `metadata.framework_version` | `"0.1.0"` | The release you register with: `uv run foundationctl --version` |
| `spec.organization.organization_id` | `"123456789012"` | `gcloud organizations list` |
| `spec.organization.directory_customer_id` | `C01234567` | `gcloud organizations describe ORGANIZATION_ID --format='value(owner.directoryCustomerId)'` |
| `spec.organization.billing_account_id` | `"AAAAAA-BBBBBB-CCCCCC"` | `gcloud billing accounts list`. The account must be open and the customer's own. |
| `spec.regions.primary`, `allowed` | `asia-south1`, `asia-south2` | Agreed with the customer. The second allowed region must be on the same continent, because state is kept in both. |
| `spec.projects.id_suffix` | `x1` | A short suffix that makes project IDs globally unique |
| `spec.projects.cost_center`, `owner` | `platform`, `platform-team` | Labels for cost reports. `owner` is a team name, not an email address. |
| `spec.network.environments.*.cidrs`, `subnets` | `10.0.0.0/16`, `10.1.0.0/16` and their subnets | Ranges that do not overlap the customer's existing networks or `connected_external_cidrs` |
| `spec.network.connected_external_cidrs` | `[]` | Ranges of networks connected by VPN or Interconnect |
| `spec.monitoring.alert_emails` | `cloud-alerts@example.com` | A real, monitored mailbox or group of the customer |
| `spec.gke.*` | One cluster in `prod` | Agreed with the customer, or `enabled: false` |
| `spec.finops.budget_amount`, `currency` | `3000`, `INR` | The monthly budget. `currency` must be the billing account's own currency. |
| `spec.backup.*` | `STANDARD`, `asia-south2`, 30 days | Agreed with the customer. `BUSINESS` and `CRITICAL` lock retention. |

The template does not contain these optional fields. Add them for a real customer:

| Field | Why |
|---|---|
| `spec.access.groups` | Google groups for `auditors`, `security_admins`, `network_admins`, `cluster_admins`, `recovery_admins`, `observability_admins`, `platform_engineers` and `cost_viewers`. The groups must already exist in the customer's directory. |
| `spec.access.organization_admins` | The customer's own administrators. Otherwise every scan reports them. |
| `spec.access.break_glass_accounts` | Emergency accounts. An alert fires whenever one is used. |
| `spec.audit_logs.lock_retention` | Defaults to `true`, which **can never be undone**. Use `false` only in a test organization. |
| `spec.finops.alert_emails` | The finance contacts, at most five |
| `spec.gke.allowed_images` | Image patterns of the customer's registry. Without them only Google's system images run. |
| `spec.hierarchy.existing_folder_ids` | Existing folders to adopt instead of creating them. See [folder import](folder-import.md). |

Check the file:

```bash
uv run foundationctl customer validate customer.yaml
```

### 2.4 Fill in during bootstrap

| File | Placeholder | Replace with |
|---|---|---|
| `bootstrap/terraform.tfvars` | Copy `bootstrap.tfvars` from the customer repository | No edits. Check the GitHub IDs and `framework_refs` independently, as [5. Bootstrap](#5-bootstrap) describes. |
| `bootstrap/backend.tf` | Rename it from `backend.tf.example`. It has no bucket in it. | Pass the bucket on the command line, as `-backend-config="bucket=BOOTSTRAP_STATE_BUCKET"`. The value is `bootstrap-state` in the output `bucket_names`. |
| `pipeline.yaml` in the customer repository | Every value in the template | The whole output of `terraform output -raw pipeline_config` |

### 2.5 Placeholders in commands

The commands in the runbooks use these names. Replace them as you type each command. Do not save them in any file.

| Name | Meaning |
|---|---|
| `ORG` | The platform GitHub organization |
| `CUSTOMER` | `metadata.customer_id` |
| `YOUR_LOGIN` | Your own GitHub login |
| `ORGANIZATION_ID` | The customer's numeric Google Cloud organization ID |
| `BILLING_ACCOUNT_ID` | The customer's billing account |
| `IDENTITY_PROJECT_ID` | `identity_project_id` from `pipeline.yaml` |
| `PROJECT_ID` | The project the step is about |

### 2.6 Leave these alone

These look like placeholders but are **test data**. Tests depend on them, so they must not change:

- `123456789012`, `AAAAAA-BBBBBB-CCCCCC` and `C01234567` in `*/tests/`, `policies/**/*_test.rego`, [scripts/policy_cases.py](../../scripts/policy_cases.py) and [bootstrap/tests/example.tfvars](../../bootstrap/tests/example.tfvars);
- `example.com`, `example-org` and `registry.example.com` in tests and in the root READMEs' examples;
- [examples/customers/customer-a.yaml](../../examples/customers/customer-a.yaml), which `make check` validates.

## 3. Prepare GitHub

Do this once, as an owner of the platform GitHub organization. The organization must be on **GitHub Enterprise Cloud**: required reviewers do not work on private repositories under other plans.

1. **Organization settings.** Set what [baselines/github.yaml](../../baselines/github.yaml) lists under `organization`:
   - base permission: none;
   - no public repositories, and no forking of private ones;
   - web commit sign-off required;
   - two-factor authentication required.
2. **Teams.** Create `foundation-reviewers` and `security-reviewers` as **secret** teams, with at least two people each. Keep organization owners few: they can change every protection below.
3. **Framework repository.** Push this repository to `ORG/gcp-enterprise-foundation` as a **private** repository.
   - Replace `.github/CODEOWNERS` first, as in [2.1](#21-replace-these-by-hand-once).
   - Under **Settings > Actions > General**, allow access from repositories in the organization.
   - Add the rulesets `framework_ruleset` and `framework_tags` from [baselines/github.yaml](../../baselines/github.yaml): two reviews, signed commits, and protected `v*` tags.
4. **Release.** Merge the reviewed release to `main` and tag it with a signed tag, for example `git tag -s v0.1.0`. Note its full commit: `git rev-parse HEAD`.
5. **Registry.** Create `ORG/foundation-registry` from [templates/registry-repo/](../../templates/registry-repo/), replace its placeholders, and set it up as its [README](../../templates/registry-repo/README.md) describes. Setup includes the read-only GitHub App and the `SETTINGS_APP_CLIENT_ID` variable.
6. **Check.** Start **Check settings** by hand in the registry and read the result. It checks the organization once the first customer is registered.

## 4. Register the customer

Follow [customer onboarding](customer-onboarding.md), sections 1 and 2. In short:

1. If the customer must approve deployments, create the secret team `CUSTOMER-approvers`.
2. In a **clean checkout of the release commit**, do a dry run, then apply. Registration refuses a commit that is not on `main`, or a checkout with local changes.

```bash
GH_TOKEN="$(gh auth token)" uv run foundationctl customer register customer.yaml --owner ORG --contact support@customer.example
```

```bash
GH_TOKEN="$(gh auth token)" uv run foundationctl customer register customer.yaml --owner ORG --contact support@customer.example --apply
```

3. If it reports `can_admins_bypass`, turn off administrator bypass in every `apply-*` environment by hand, then run it again.
4. Review and merge the pull request it opened in the registry. The entry's `state` is now `REGISTERED`.
5. Remove your own access to the new repository:

```bash
gh api --method DELETE repos/ORG/foundation-CUSTOMER/collaborators/YOUR_LOGIN
```

6. Compare the settings of the new repository and the organization with the baseline. Nothing must be reported:

```bash
GH_TOKEN="$(gh auth token)" uv run foundationctl registry check /path/to/foundation-registry/customers
```

7. Set `state: VALIDATED` in the registry entry, through a pull request.

## 5. Bootstrap

The customer administrator follows the [bootstrap instructions](../../bootstrap/README.md) on a trusted workstation or in Cloud Shell. In short:

1. **Before you start.** Grant yourself temporary organization roles: create folders and projects, set IAM and deny policies, and Billing Account User. Copy `bootstrap.tfvars` from the customer repository to `bootstrap/terraform.tfvars`.
2. **Check the GitHub IDs independently.** They decide who may deploy.

```bash
gh api repos/ORG/foundation-CUSTOMER --jq '.id, .owner.id'
```

   The two numbers must equal `github_repository_id` and `github_owner_id`. `framework_refs` must contain only the release commit from [3. Prepare GitHub](#3-prepare-github).
3. **Check the audit logs.** Bootstrap replaces the organization's audit log settings. Compare them with [bootstrap/main.tf](../../bootstrap/main.tf) first.
4. **Plan, check and apply.** Sign in with short-lived credentials. Never create a service account key.

```bash
cd bootstrap
gcloud auth application-default login
terraform init && terraform plan -out=bootstrap.tfplan
terraform show -json bootstrap.tfplan > tfplan.json && ../scripts/check-plan.sh tfplan.json /path/to/customer.yaml
terraform apply bootstrap.tfplan
```

   On the first run only, expect exactly 19 `IAM-PUBLIC` findings, on `google_service_account_iam_member.federated`. Stop if there is anything else.
5. **Move the state into its bucket.**

```bash
BUCKET="$(terraform output -json bucket_names | jq -r '.["bootstrap-state"]')"
mv backend.tf.example backend.tf
terraform init -migrate-state -backend-config="bucket=$BUCKET"
```

6. **Plan again.** The plan must report no changes, and `check-plan.sh` must report no findings.
7. **Hand over the pipeline names.** Write them to `pipeline.yaml` in the customer repository, and add the file through a pull request that a security reviewer approves.

```bash
terraform output -raw pipeline_config > /path/to/foundation-CUSTOMER/pipeline.yaml
```

8. **Clean up.**
   - Delete `terraform.tfstate*`, `bootstrap.tfplan`, `tfplan.json` and `terraform.tfvars`.
   - Remove your temporary roles, the Owner grants on the two new projects, and Folder Admin on the bootstrap folder.
   - Remove organization-wide Project Creator if the domain has it.
   - Sign out: `gcloud auth application-default revoke`.
9. **Grant the budget roles.** The billing administrator grants the two custom budget roles on the billing account, as [the finops root](../../roots/finops/README.md#before-the-first-apply) describes.
10. **Update the registry.** Set `state: BOOTSTRAPPED`.

If bootstrap stops part way, fix the cause and plan again. Never run `terraform destroy`.

## 6. Deploy the roots

In the customer repository, open **Actions > Deploy** and select one root. Run the roots **in this order**. A root cannot start before the ones it depends on have succeeded, and the plan names any that are missing.

| # | Root | Depends on | Manual step afterwards |
|---|---|---|---|
| 1 | `hierarchy` | bootstrap | None |
| 2 | `org-policy` | `hierarchy` | None |
| 3 | `projects` | `org-policy` | Remove the creator's Owner grant from each new project. See [projects](../../roots/projects/README.md#after-the-first-deployment). |
| 4 | `iam` | `projects` | None |
| 5 | `audit-kms` | `iam` | None |
| 6 | `networking/prod`, then `networking/nonprod` | `audit-kms` | None |
| 7 | `security` | `audit-kms` | None |
| 8 | `monitoring` | `audit-kms`, `security` | Send a test notification to every alert address. See [monitoring](../../roots/monitoring/README.md). |
| 9 | `finops` | `projects`, `iam` | Switch on the billing export in the console. See [finops](../../roots/finops/README.md#after-the-first-apply-switch-the-export-on). |
| 10 | `gke/prod`, then `gke/nonprod` | `networking`, `security` | Only for the environments in `spec.gke.environments` |
| 11 | `backup` | `gke` | Only if GKE is enabled |

For each root:

1. Start **Deploy** for the root. The plan job needs no approval.
2. Read the plan summary. Look first at anything deleted or replaced. A protected resource can be deleted only through an approved [destructive-change exception](decommissioning.md).
3. A reviewer who did not write the change and did not start the run approves the `apply-*` environment within 24 hours.
4. If a run fails, start a **new** run. Re-running an old one is refused, because it would reuse the old approval.

Set `state: ONBOARDING` in the registry once the first root is deployed.

When every root is deployed:

1. Start **Scan** by hand and wait until it is clean. Act on any finding with the [drift runbook](drift.md).
2. Wait 15 minutes, then start **Verify**. Act on the result with the [verification runbook](verification.md). Cost data and the first backup can take a day; verify again after that.
3. Set `state: ACTIVE` in the registry.

## 7. Prove it in a test organization

These behaviours have never been tested against real Google Cloud or GitHub. Use a test organization with `lock_retention: false`, and confirm each one with a request that **should fail**:

- [ ] `resource.matchTag` limits the IAM deployer's grants to the tagged project. A grant on a project with another tag is refused.
- [ ] The deny policies stop every deployment account from reading secrets, creating keys, deleting backups and deleting logs.
- [ ] Federation refuses a workflow that is not at a commit in `framework_refs`, and a run from another repository.
- [ ] GKE nodes become ready with only the foundation's explicit firewall rules.
- [ ] Secret Manager's service account can be created, and the secrets are encrypted with the customer's key.
- [ ] A second plan of `backup` reports no changes.
- [ ] The image-policy alert fires when the break-glass label is used.
- [ ] The daily settings check reports a team made visible, or a ruleset removed.

Record the results in [docs/TEST_RESULTS.md](../TEST_RESULTS.md). Do not register a production customer until every box is ticked.

## Upgrade or remove later

- **Framework upgrade:**
  1. Add the new release commit to `framework_refs` and apply bootstrap.
  2. Move the customer repository's workflows to the new commit.
  3. Remove the old commit from `framework_refs` and apply bootstrap again.
  4. Verify.
- **Problems:** see [state recovery](state-recovery.md), [failed billing link](failed-billing-link.md), [GitHub settings](github-settings.md) and [GKE recovery](gke-recovery.md).
- **Removal:** see [decommissioning](decommissioning.md).
