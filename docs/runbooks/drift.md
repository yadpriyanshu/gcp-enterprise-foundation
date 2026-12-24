# Act on a drift or compliance scan

> **Never run for real.** The scan has only been tested against a local imitation of Google Cloud.

**Who:** a platform operator, together with the customer's administrator for anything on the organization itself.

The scan runs twice a day and changes nothing. Its result appears in three places:

- **GitHub:** the summary of the Scan run, and one open issue in the customer repository. They show names, roles and actions.
- **The customer's records bucket:** `scans/gh-RUN-OUTCOME.json` also says who holds the access. Records cannot be changed for a year.
- **Email** to `alert_emails`, for every result that is not clean.

`CUSTOMER` and `SUFFIX` come from `customer.yaml`.

```bash
gcloud storage cat gs://CUSTOMER-stat-SUFFIX-records/scans/gh-RUN-findings.json
```

## First, find out why

Do not undo a change before you know who made it and why. It may be an emergency fix that keeps something running. The audit log shows the author. If nobody can explain a finding marked **urgent** below, treat it as an incident.

## Changed outside Terraform

The actions listed are what the **next deployment of that root would do**, so the change is undone by accident if nobody decides.

| Decision | Do this |
|---|---|
| Undo the change | Run Deploy for that root and review the plan as usual |
| Keep the change | Put it in `customer.yaml` through a pull request, then run Deploy. The plan should no longer touch it |
| It cannot be expressed in `customer.yaml` | Undo it, or ask for a framework change. There is no way to silence drift |

To see the values, read `ROOT/gh-RUN/drift.json` in the plans bucket. It is deleted after 7 days. It can contain sensitive values, and it cannot be applied.

A line that starts with `policy` means that what is running breaks a rule, or that the repair would be blocked. A customer administrator must then repair it by hand.

## Found in the live organization

| Check | Meaning | Usual fix |
|---|---|---|
| `PUBLIC-ACCESS` | **Urgent.** Everyone on the internet has access | Remove it first, then find out what was exposed. If it is intended, add an approved exception |
| `ORGANIZATION-ACCESS` | **Urgent.** Someone holds access on the organization that neither bootstrap nor `customer.yaml` explains | Remove it, or list the account in `spec.access.organization_admins`. If it names a deployment account, apply bootstrap again |
| `PRIVILEGED-ROLE` | **Urgent.** A role such as Owner or Editor, or one that can give away access | Remove it, or list the account as above |
| `SERVICE-ACCOUNT-KEY` | **Urgent.** A long-lived key exists | Find what uses it, move that to federation, then delete the key |
| `POLICY-OVERRIDE` | A policy on a folder or project replaces the baseline there. It may be stricter | Delete it, or add an approved exception |
| `DIRECT-ACCESS` | A single person or a whole domain holds access on a platform project | Give the access to a group in `spec.access.groups` |
| `LABELS` | A project lacks a required label | Run Deploy for `projects`. For the two bootstrap projects, apply bootstrap |
| `EXCEPTION-EXPIRED` | An exception ended. It also blocks every deployment | Renew it through review, or remove it and run Deploy for `org-policy` |

Two more are for information only and send no email. `CREATOR-ACCESS` is the Owner role that Google gives to whoever creates a project; remove it as the [projects root](../../roots/projects/README.md) describes. `UNMANAGED` is a project that this framework did not create.

## Not checked

An incomplete scan says nothing about the parts it names. Common reasons:

| Message | Do this |
|---|---|
| A deployment is running, or left a lock behind | Wait for the next scan. If no deployment is running, someone must remove the lock with `terraform force-unlock` |
| `deploy these roots first` | An earlier stage never succeeded. Deploy it |
| `the inventory does not list` or `does not show` | Google's inventory can lag. If the next scan says the same, check that bootstrap was applied again after the last upgrade |
| `HTTP 403` | The verifier lacks its role. Apply bootstrap again |

## Scans stopped

If no scan finishes for almost a day, an alert says so. Open Actions in the customer repository and start **Scan** by hand. Check that the workflow is enabled: GitHub can drop scheduled runs when it is busy, and people can switch a workflow off.

## Bootstrap is not scanned

No pipeline may read bootstrap's state, so the scan cannot compare it. Alerts report changes to its access, federation and audit settings when they happen. A customer administrator should also plan it twice a year and after every framework upgrade. The plan must show no changes:

```bash
terraform -chdir=bootstrap plan
```
