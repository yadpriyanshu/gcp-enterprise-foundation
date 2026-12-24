# Decision register

## Made by the product owner, 23 December 2026

| Decision | Record |
|---|---|
| Framework repository plus one repository per customer | ADR-013 |
| GitHub Enterprise Cloud | ADR-004 |
| A platform reviewer approves; customer approver optional | ADR-004 |
| Build first-party Terraform modules, with Google's as reference | ADR-016 |
| No test organizations yet, so GCP tests stay pending | [Testing](testing/testing-architecture.md) |
| Terraform roots only in the framework; customer repositories hold configuration | ADR-017, proposed |
| Customers own their billing accounts; the platform team never resells GCP | [Projects root](../roots/projects/README.md) |
| Offline part of M1 and the hierarchy, org-policy, projects, iam, audit-kms, networking, security, monitoring, finops, gke and backup roots and the scans authorized; nothing beyond them | [Plan](IMPLEMENTATION_PLAN.md) |

## Made while building, for the product owner to review

| Decision | Record |
|---|---|
| Standard clusters, not Autopilot, because dedicated node pools are required. No fleet | [gke roots](../roots/gke/README.md) |
| One cluster and project per environment, in the primary region, reached at a private address by default | [gke roots](../roots/gke/README.md) |
| Backups in a separate project from the start, because Google cannot move a plan later | [backup root](../roots/backup/README.md) |
| Nobody can delete a cluster backup in its first 7 days, by default | [backup root](../roots/backup/README.md) |
| Backups are kept for at most 360, 60 or 15 days, depending on the profile, because of Google's limit | [backup root](../roots/backup/README.md) |
| Only people restore, following a runbook. The pipeline cannot | [Runbook](runbooks/gke-recovery.md) |
| GitHub settings are compared by one central check through a read-only app without a stored key | [Repository structure](architecture/08-repository-structure.md#github-settings) |
| Operators register customers with their own sign-in. No automation may create or change customer repositories | [Orchestration](architecture/07-orchestration.md#registration) |
| Secret scanning is recommended but not required, because it needs a paid licence | [Repository structure](architecture/08-repository-structure.md#github-settings) |
| Verification proves effects through metrics, so no account can read logs, cost data or backups for it | [Orchestration](architecture/07-orchestration.md#verification) |
| Verification starts by hand, not on a schedule | [Orchestration](architecture/07-orchestration.md#verification) |
| Scans run twice a day, because an alert can notice at most a day of silence | [Operations](architecture/09-operational-considerations.md#drift-and-compliance) |
| Drift cannot be silenced. It is undone, or adopted in configuration | [Drift runbook](runbooks/drift.md) |
| The customer lists who may hold powerful access of their own. Everyone else is reported | [Drift runbook](runbooks/drift.md) |
| The security stage decides which images clusters may run, not the stage that builds them | [security root](../roots/security/README.md) |

## Architecture decision records

| ADR | Subject | Status |
|---|---|---|
| [001](adr/ADR-001-independent-gcp-organization.md) | Independent GCP organization per customer | Proposed |
| [002](adr/ADR-002-terraform.md) | Terraform as the IaC engine | Proposed |
| [003](adr/ADR-003-gcs-state.md) | GCS remote state | Proposed |
| [004](adr/ADR-004-github-actions.md) | GitHub Actions and approvals | Accepted |
| [005](adr/ADR-005-workload-identity-federation.md) | Federation instead of keys | Proposed |
| [006](adr/ADR-006-opa-and-organization-policies.md) | OPA and Organization Policies | Proposed |
| [007](adr/ADR-007-independent-roots.md) | Independent roots | Proposed |
| [008](adr/ADR-008-python-orchestration.md) | Python orchestration | Proposed |
| [009](adr/ADR-009-shared-vpc.md) | Shared VPC default | Proposed |
| [010](adr/ADR-010-customer-owned-observability.md) | Customer-owned observability | Proposed |
| [011](adr/ADR-011-versioned-modules.md) | Versioned modules | Proposed |
| [012](adr/ADR-012-reconciliation.md) | Reconciliation over rollback | Proposed |
| [013](adr/ADR-013-repository-per-customer.md) | Repository per customer | Accepted |
| [014](adr/ADR-014-separate-plan-and-apply.md) | Separate plan and apply identities | Proposed |
| [015](adr/ADR-015-interface-files.md) | Interface files between roots | Proposed |
| [016](adr/ADR-016-build-or-adopt-modules.md) | Build first-party modules | Accepted |

An accepted record is changed only by a new record that replaces it.
