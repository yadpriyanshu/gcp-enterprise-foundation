# Verify a foundation

> **Never run for real.** Verification has only been tested against a local imitation of Google Cloud.

**Verify** proves that a deployed foundation works. It changes nothing in Google Cloud except for saving its own result.

**When:** after the last deployment of a new customer, after every framework upgrade, and once a quarter. No schedule starts it.

## Run it

1. Deploy every root.
2. Start **Scan** in the customer repository and wait until it is clean.
3. Wait 15 minutes, then start **Verify**.
4. For a new customer that is verified, change `state` to `ACTIVE` in the registry.

The billing export can need a day to deliver its first data. The first backup can take just as long. Start **Verify** again after that.

## Act on a result

| Check | What it proves | If it fails |
|---|---|---|
| `DEPLOYED` | The newest deployment of each root succeeded | Deploy that root |
| `SCAN` | A clean scan, at most 26 hours old, covers exactly this version | Act on the [scan](drift.md), or start it again |
| `AUDIT-LOGS` | One known event, saving the scan's record, reached the audit bucket | Wait 15 minutes. Then check the log sink and run `audit-kms` and `monitoring` again |
| `COST-DATA` | Cost data of this billing account arrives and grows | Follow the [finops instructions](../../roots/finops/README.md) to switch on the export |
| `CLUSTER` | Nodes report that they are ready | Open the cluster in the console and read its node events |
| `BACKUP` | A recent backup of each cluster succeeded | Open Backup for GKE and read the reason on the newest backup |

**`UNKNOWN`** means that the check could not be made, for example because Google refused it or because an earlier check failed. It never counts as success. If it says `HTTP 403`, the verifier lacks its role: apply bootstrap again.

The result is kept with the other records, in `scans/verification-…json` in the customer's records bucket.

## What it does not prove

Do these by hand before a customer goes live:

- **Alert emails arrive.** Send a test from the notification channel in Cloud Monitoring.
- **A backup can be restored.** Follow the [recovery runbook](gke-recovery.md).
- **Forbidden actions are refused.** That belongs to the [named scenarios](../testing/testing-architecture.md#named-scenarios) in a test organization.
- **Networks carry the traffic that applications need.**
