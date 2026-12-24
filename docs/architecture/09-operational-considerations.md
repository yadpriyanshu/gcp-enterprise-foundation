# Operational considerations

All 30 areas from section 20 of the prompt. These are design decisions, not tested behaviour. Items marked **TV** contain a fact to verify against current documentation or a live test.

| # | Area | Decision | Mitigation or check |
|---|---|---|---|
| 1 | API enablement | `project-factory` owns each project's API list. APIs are not disabled when removed from configuration. | The provider waits until each API is on. The preflight report is not built |
| 2 | Service agents and IAM propagation | Service agents are requested explicitly before they receive access | Retry with backoff; direct grants, not groups |
| 3 | Organization policy propagation | A verification step sits between stages 3 and 4 | Probe effective policy before creating projects. Delay **TV** |
| 4 | Quotas and regional capacity | Preflight checks project, network, address and compute quotas | Stop before apply; request increases during onboarding. Limits **TV** |
| 5 | Shared VPC permissions | Service projects get access to named subnets only | GKE's service agent gets one subnet and one role in the network project. It cannot change the firewall there, so the customer adds rules for load balancers |
| 6 | GKE control-plane access | No public address, ever. A private address is the default. Google's DNS name, guarded by IAM, is the alternative for customers without a VPN | CI does not need cluster access in stage 11. Endpoint behaviour **TV** |
| 7 | IP planning | Customers declare every connected range, including on-premises | Overlap check blocks deployment; ranges are reserved for growth |
| 8 | KMS key lifecycle | Keys rotate, and destruction is blocked for deployers | Names and locations are permanent, and the location must match the resource. Google now allows deleting keys and rings, so deployers are denied it ([source](https://docs.cloud.google.com/kms/docs/delete-kms-resources)) |
| 9 | Log sink permissions | The `iam` root gives the writer access to the audit logging project only | OBS-01 sends a real event end to end |
| 10 | Cross-project service identities | Granted through `iam` and listed in the matrix | Policy rejects undeclared cross-project grants |
| 11 | Billing account permissions | The customer owns the billing account. Its administrator grants project linking and budget management | Preflight tests access. Billing accounts can sit outside the organization |
| 12 | Provider upgrades | Exact pins with committed lock files | Upgrade in the test organization; require no unexpected plan changes; major versions get their own release |
| 13 | Import and adoption | Import blocks, reviewed as plans | Policy blocks replacement or deletion of adopted resources |
| 14 | State lock contention | One run per customer and stage | Old locks go to a person; never forced automatically |
| 15 | State bucket deletion | Project lien, soft delete, versioning, no delete permission for pipelines | DR-01 |
| 16 | Plan confidentiality | Plans stay in the customer's bucket for a short time | Access logged; GitHub gets a digest and redacted summary |
| 17 | Runner compromise | Ephemeral GitHub-hosted runners, short-lived tokens, separate plan and apply jobs | Token lifetime kept as short as the longest apply allows; unusual use alerts |
| 18 | Supply-chain integrity | Everything pinned by SHA or checksum | Scanners never run in jobs with cloud credentials; dependency updates are reviewed |
| 19 | Concurrent deployments | Parallel only across independent roots | Resolver rules plus state locks |
| 20 | GitHub limits | Scheduled scans spread across the day by customer hash | Backoff on rate limits; measure at 10, 50 and 200 simulated customers. Limits **TV** |
| 21 | Eventual consistency | Checks poll until a deadline | A timeout is a failure, never a silent pass |
| 22 | Partial failures | Keep what succeeded and plan again | DR-02 |
| 23 | Backup consistency | Volume snapshots are not assumed to be application-consistent | Each stateful workload documents its method; restores include a data check |
| 24 | Cross-region recovery | Off by default, on for the BUSINESS and CRITICAL profiles | Region pairs must satisfy residency rules; transfer charges apply |
| 25 | Offboarding and retention | Handover is the default | Access removal is proven by a failing request; retention set by contract |
| 26 | Foundation cost | Estimate shown before onboarding | Paid services are opt-in. No figures until measured in a test organization |
| 27 | Folder and organization quotas | Shallow hierarchy, depth checked | **TV** |
| 28 | Orphan detection | Each scan lists projects that the framework did not create | Report only; never delete automatically. Orphans inside a managed project are not found |
| 29 | Security exceptions | Narrow, owned, time-limited | See [customer configuration](06-customer-configuration.md#exceptions) |
| 30 | Manual change auditability | Audit logs centralized and retained | Drift scan twice a day; administrative changes by humans raise an alert |

## Drift and compliance

These are different checks and both are needed.

- **Drift** compares Terraform state with GCP by running a read-only plan. It cannot see resources Terraform does not manage.
- **Compliance** searches the live organization through Cloud Asset Inventory. It finds public access, powerful roles, access on the organization, policies that override the baseline, service account keys and missing labels. Security Command Center findings have an alert of their own.

Both run in one workflow, twice a day. Google can notice at most about a day of silence, so with one scan a day nobody would be told that scans had stopped.

**A scan never guesses.** A root with a deployment in progress, a failed query, or an inventory that lacks things that certainly exist makes the scan incomplete, not clean.

```mermaid
flowchart LR
  T[Twice a day] --> D[One read-only plan per root]
  D --> R[Verifier searches the live organization]
  R --> B[(Record in the customer's bucket)]
  R --> I[One issue in the customer repository]
  B --> L[Audit log] --> A[Alert by email: findings, incomplete, or no scan for a day]
```

The alert reads the outcome from the name of the saved record in the audit log. That needs no extra service or permission.

| Finding | Response |
|---|---|
| Public exposure, new organization-level access, audit logging changed | Alert immediately and open an incident |
| Managed setting changed | Open an issue that shows what the next deployment would do |
| Attribute that only Google changes | Ignored, unless the next deployment would change it back |

Existing alerts cover the first row within minutes. The scan covers whatever they missed. The steps to take are in the [drift runbook](../runbooks/drift.md).

Nothing is remediated automatically. A manual change may be a deliberate emergency fix.

## Break-glass access

The prompt does not cover this. Proposed: two customer-held administrator accounts with hardware keys, excluded from federation and unused day to day. Any use in GCP triggers an alert once the accounts are listed in `customer.yaml`. Afterwards, access is reviewed and the change is brought into Terraform. Access is tested twice a year.

## Platform staff access

No standing access to customer organizations. Support access is requested for a named ticket, approved, time-limited and logged in the customer's audit trail. When someone leaves, removing their GitHub and identity-provider accounts ends all routes to customers.

## Recovery profiles

| Profile | RPO target | RTO target | Design needed |
|---|---|---|---|
| STANDARD | 24 h | 24 h | Daily backups, same region |
| BUSINESS | 4 h | 8 h | Backups every 4 h or more often, cross-region copy, rehearsed restore |
| CRITICAL | 1 h | 4 h | Point-in-time recovery for databases, hourly or more frequent volume backups, cross-region copy, pre-provisioned recovery network |

For clusters, Google schedules backups to meet the RPO target and retries failures. The [backup root](../../roots/backup/README.md) sets only the RPO and the region. The RTO, database recovery, the recovery network and rehearsals are not built. Elsewhere, a backup interval equal to the RPO leaves no margin, so schedules must be shorter than the target. These are objectives until a timed restore demonstrates them. State and foundation recovery have their own targets, to be set after DR-01.
