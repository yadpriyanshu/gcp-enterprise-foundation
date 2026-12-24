# GCP Enterprise Foundation Platform

> **Status: early development, not usable for customers.** The offline part of milestone 1 and the stages for folders, organization policies, projects, access, audit logs with encryption keys, the two shared networks, security services, monitoring, budgets, Kubernetes clusters and their backups are built, together with customer registration, verification and scans for drift and compliance. All are unit tested. Nothing has been deployed, and nothing has been tested against GCP. See [implementation status](docs/IMPLEMENTATION_STATUS.md).

The platform will provision and manage a secure GCP foundation for each customer, in the customer's own GCP organization, using Terraform, Python, GitHub Actions and policy as code.

## Try it

Needs macOS on Apple silicon or Linux on x86-64, plus [uv](https://docs.astral.sh/uv/). Tools are installed inside this folder, and no command here contacts GCP.

```bash
make tools
```

```bash
make check
```

```bash
uv run foundationctl deploy order examples/customers/customer-a.yaml
```

| Folder | Contents |
|---|---|
| [`bootstrap/`](bootstrap/README.md) | Run once by a customer administrator |
| `modules/` | Terraform modules: [state-backend](modules/state-backend/README.md), [workload-identity-federation](modules/workload-identity-federation/README.md), [service-accounts](modules/service-accounts/README.md), [organization-hierarchy](modules/organization-hierarchy/README.md), [organization-policies](modules/organization-policies/README.md), [project-factory](modules/project-factory/README.md), [iam-bindings](modules/iam-bindings/README.md), [log-sinks](modules/observability/log-sinks/README.md), [alerting](modules/observability/alerting/README.md), [dashboards](modules/observability/dashboards/README.md), [budgets](modules/finops/budgets/README.md), [billing-export](modules/finops/billing-export/README.md), [kms](modules/security/kms/README.md), [scc](modules/security/scc/README.md), [secret-manager](modules/security/secret-manager/README.md), [supply-chain](modules/security/supply-chain/README.md), and for networking [vpc](modules/networking/vpc/README.md), [shared-vpc](modules/networking/shared-vpc/README.md), [nat](modules/networking/nat/README.md), [firewall](modules/networking/firewall/README.md) and [dns](modules/networking/dns/README.md) |
| `roots/` | One deployable part per stage: [hierarchy](roots/hierarchy/README.md), [org-policy](roots/org-policy/README.md), [projects](roots/projects/README.md), [iam](roots/iam/README.md), [audit-kms](roots/audit-kms/README.md), [networking](roots/networking/README.md), [security](roots/security/README.md), [monitoring](roots/monitoring/README.md), [finops](roots/finops/README.md), [gke](roots/gke/README.md), [backup](roots/backup/README.md) |
| [`policies/`](policies/README.md) | Rules every plan must pass |
| `orchestrator/` | `foundationctl` |
| `templates/` | Starting points for a [customer repository](templates/customer-repo/README.md) and the [registry](templates/registry-repo/README.md) |
| `schemas/`, `baselines/` | Configuration contracts and mandatory controls |

## Read first

1. [Gap analysis](docs/GAP_ANALYSIS.md): what in the original prompt does not work, and the fix.
2. [Architecture overview](docs/architecture/02-overview.md): the design and its diagrams.
3. [Implementation plan](docs/IMPLEMENTATION_PLAN.md): milestones and what each must prove.
4. [Next steps](docs/NEXT_STEPS.md): decisions and access needed from you.

## Architecture

| Document | Covers |
|---|---|
| [Assessment](docs/architecture/01-assessment.md) | Discovery, assumptions, corrected requirements |
| [Overview](docs/architecture/02-overview.md) | System, hierarchy, network, security and delivery diagrams |
| [Dependency graph](docs/architecture/03-dependency-graph.md) | Stages, order, retries |
| [State](docs/architecture/04-state.md) | Buckets, access, plans, bootstrap, recovery |
| [Modules and interfaces](docs/architecture/05-modules-and-interfaces.md) | Module list and contracts |
| [Customer configuration](docs/architecture/06-customer-configuration.md) | YAML, validation, exceptions |
| [Orchestration](docs/architecture/07-orchestration.md) | `foundationctl`, state machines, records |
| [Repository structure](docs/architecture/08-repository-structure.md) | Framework and customer repositories |
| [Operational considerations](docs/architecture/09-operational-considerations.md) | The 30 often-overlooked areas |

## Security, testing and decisions

- [Threat model](docs/security/threat-model.md)
- [IAM permission matrix](docs/security/iam-permission-matrix.md)
- Runbooks: [deploy the landing zone](docs/runbooks/deployment.md), [onboard a customer](docs/runbooks/customer-onboarding.md), [verify a foundation](docs/runbooks/verification.md), [act on a settings finding](docs/runbooks/github-settings.md), [restore a cluster](docs/runbooks/gke-recovery.md), [act on a scan](docs/runbooks/drift.md)
- [Testing architecture](docs/testing/testing-architecture.md)
- [Decision register](docs/DECISIONS.md), linking all 16 decision records

## Contributing

Every change goes through a pull request. See [CONTRIBUTING.md](CONTRIBUTING.md), and report vulnerabilities privately as [SECURITY.md](SECURITY.md) describes.

## Engineering record

[Status](docs/IMPLEMENTATION_STATUS.md) · [Known limitations](docs/KNOWN_LIMITATIONS.md) · [Test results](docs/TEST_RESULTS.md) · [Next steps](docs/NEXT_STEPS.md)
