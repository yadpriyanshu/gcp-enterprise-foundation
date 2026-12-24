# finops

Stage 10. Emails people as spending approaches a monthly budget, and creates the dataset for detailed cost data. The `finops` account runs it in the cost reporting project.

**A budget never stops spending.** It only sends email, and cost data can arrive hours late.

## Before the first apply

1. A customer that ran an earlier version applies [bootstrap](../../bootstrap/README.md) again, then the `projects` and `iam` stages. They add the cost reporting project, `fin`. Remove the creator's Owner grant on it, as the [projects root](../projects/README.md#after-the-first-deployment) describes.
2. The billing administrator lets the pipeline manage budgets on that one account. The roles come from bootstrap and cover budgets only:

```bash
gcloud billing accounts add-iam-policy-binding BILLING_ACCOUNT_ID --member="serviceAccount:tf-apply-finops@IDENTITY_PROJECT_ID.iam.gserviceaccount.com" --role="organizations/ORGANIZATION_ID/roles/foundationBudgetDeployer"
```

```bash
gcloud billing accounts add-iam-policy-binding BILLING_ACCOUNT_ID --member="serviceAccount:tf-plan-finops@IDENTITY_PROJECT_ID.iam.gserviceaccount.com" --role="organizations/ORGANIZATION_ID/roles/foundationBudgetReader"
```

These roles work only if the billing account belongs to the same organization. Otherwise use Google's Billing Account Costs Manager and Billing Account Viewer. Both allow more: the first can redirect the billing export, and the second shows payment information.

## After the first apply: switch the export on

Google documents this step only for the console ([source](https://docs.cloud.google.com/billing/docs/how-to/export-data-bigquery-setup)). Someone with Billing Account Costs Manager on the account and BigQuery User on the cost reporting project does it once:

1. Open **Billing > Billing export > BigQuery export**.
2. Enable **Standard usage cost**. Choose the project `<customer_id>-fin-<id_suffix>` and the dataset `billing_export`.
3. After a day or two, run [export-freshness.sql](queries/export-freshness.sql). Until it returns a recent time, no cost data is arriving.

**Do it soon.** In a single region, Google adds no data from before the export was enabled.

If Google refuses because of domain restriction, add an exception for `iam.allowedPolicyMemberDomains` on that project, repeat the step, then remove the exception. Google's documentation does not say whether this happens. Never remove `billing-export-bigquery@system.gserviceaccount.com` from the dataset, or data stops arriving.

## Configuration

```yaml
spec:
  finops:
    budget_amount: 3000
    currency: INR
    alert_thresholds: [0.5, 0.8, 1.0]
    alert_emails: [finance@example.com]
    export_location: asia-south1
  access:
    groups:
      cost_viewers: gcp-cost-viewers@example.com
```

- `budget_amount` is per month, for the whole organization, after credits.
- `currency` must be the billing account's own. Google refuses any other.
- `alert_thresholds` is optional. An extra email goes out when Google forecasts that the month will go over.
- `alert_emails` is optional, with at most five addresses. Billing administrators and users of the account always receive the emails.
- `export_location` is needed only if Google does not support the primary region for billing export. `asia-south2` is one example. **It can never change.**
- `cost_viewers` is optional. The group can read and query cost data.

## Reports

Run these in BigQuery after replacing `PROJECT_ID`:

- [Cost by project](queries/cost-by-project.sql)
- [Cost by cost centre and service](queries/cost-by-cost-center.sql)

They are files, not saved views. Google lets an account create a view only if it can read the data behind it, and no pipeline may read cost data.

## What cannot be weakened

The policy check blocks a budget that has another amount, leaves out part of the organization, skips a threshold or stops telling the billing administrators. It also blocks a dataset whose data expires or whose access is changed by the pipeline. Deployment accounts are denied reading or deleting cost data.

## What it does not cover

- One budget for the organization. There are none per project or environment.
- Nothing warns if the export stops. [Verify](../../docs/runbooks/verification.md) checks that cost data arrives, but only when someone starts it.
- Queries and storage in BigQuery cost money.
- GCP cannot deny pipelines the deletion of a budget. The custom role leaves that permission out, but Google's own role includes it.

**Publishes:** `budget_id`, `billing_dataset_id`.

**Status:** tested through the full pipeline against a local imitation of Google's API. The queries have never been run. Not run against GCP, and no email has been sent.
