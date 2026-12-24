# Repair a project whose billing link failed

> **Never rehearsed.** Tested only against the local imitation of Google Cloud. Try it in a test organization first.

**Who:** a customer administrator with Billing Account User on the customer's billing account and write access to the `projects` state. No pipeline can do this, because pipelines may neither write state outside a run nor replace a project.

## What happened

Google created the project, but linking it to the billing account failed. Terraform recorded the project as *tainted*, so the next plan wants to replace it. Replacing a project would lose its ID for 30 days, so the policy check blocks the plan with `CRITICAL-DELETE`. Nothing is wrong with the project itself.

## 1. Find out why the link failed

The apply log names the project. Common causes:

- the billing account is closed, or has reached its project limit;
- the deployment account lost Billing Account User on the billing account.

Fix the cause first. Otherwise the link fails again.

## 2. Link billing by hand

```bash
gcloud billing projects link PROJECT_ID --billing-account=BILLING_ACCOUNT_ID
```

## 3. Clear the taint

From a checkout of the framework at the customer's release, with the customer's `inputs.tfvars.json` from the failed run's work folder:

```bash
cd roots/projects
terraform init -backend-config="bucket=CUSTOMER-stat-SUFFIX-state" -backend-config="prefix=projects"
terraform untaint 'module.projects.google_project.this["KEY"]'
```

`KEY` is the project's key in `customer.yaml`, such as `kms`. Do not run `terraform apply` here.

## 4. Run the stage again

Start the `projects` deployment through the pipeline. The plan should now only add what the failed run did not reach, such as the lien and APIs. If it still wants to replace the project, stop and compare the project's settings with `customer.yaml`.

## Afterwards

- [ ] The project has its lien: `gcloud alpha resource-manager liens list --project=PROJECT_ID`.
- [ ] The next scan reports no drift for the project.
- [ ] Remove any temporary access you were given.
