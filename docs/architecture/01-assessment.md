# Architecture assessment

**Status:** the review as it stood before implementation began. Current progress is in [IMPLEMENTATION_STATUS.md](../IMPLEMENTATION_STATUS.md).
**Reviewed:** 23 December 2026

## Verdict

The master prompt's direction is sound: Terraform, keyless GitHub federation, one GCP organization per customer, separate state by blast radius, and reconciliation instead of rollback. It cannot be implemented literally. Six requirements conflict with how GCP or GitHub works, and eight design choices weaken the isolation the product promises. [GAP_ANALYSIS.md](../GAP_ANALYSIS.md) lists each one with its resolution.

## Discovery

| Item | Finding |
|---|---|
| Existing repository | None. This is a greenfield project. |
| Other local Terraform projects | Three separate single-environment projects were found. Their files were listed, their code was not reviewed, and nothing is reused. |
| Terraform | 1.5.7 installed; 1.17.3 was the latest release on the review date. `terraform test` needs 1.6 or later. |
| Google provider | 8.12.0 was the latest release on the review date. |
| OPA, Conftest, Trivy | 1.10.1, 0.63.0 and 0.65.0 installed. All are behind current releases. |
| TFLint, Checkov, pre-commit | Not installed. |
| GCP test organizations | None. |

Conftest embeds its own OPA version (1.9.0 in the installed build), which differs from the standalone OPA. Policy tests and policy enforcement must use the same engine version, so both will be pinned together.

## Decisions made by the product owner

1. One framework repository plus one private repository per customer ([ADR-013](../adr/ADR-013-repository-per-customer.md)).
2. GitHub Enterprise Cloud, so required reviewers work on private repositories ([ADR-004](../adr/ADR-004-github-actions.md)).
3. A platform reviewer other than the author approves production. Customers can require their own approver as well.
4. No GCP test organizations exist yet. Two are needed before any isolation claim.

## Corrected requirements

| Prompt requirement | Corrected requirement |
|---|---|
| Create a GCP organization (ORG-01) | Discover and validate an organization the customer already has |
| Callable workflows in `workflows/reusable/` | Callable workflows in `.github/workflows/`, prefixed `reusable-` |
| One PLANNED and one APPROVED state per customer | One plan and approval for each stage run |
| Configure billing export with Terraform | Terraform creates the dataset; a person enables export in the console; automation checks that data arrives |
| Pipeline runs bootstrap | A customer administrator runs bootstrap once |
| Organization policies after projects | Organization policies before projects |
| Security controls as YAML switches | Mandatory controls are absent from customer YAML; changes need an approved exception |
| Budget in USD | Budget in the billing account's own currency |

## Assumptions to confirm

- Each customer has, or will create, a Cloud Identity or Google Workspace domain.
- Customers grant the platform team delegated access by contract and can revoke it without the platform team's help.
- GitHub-hosted runners are acceptable. A customer that forbids them needs a separate runner design.
- No customer requires FedRAMP, Assured Workloads or a sovereign cloud in version 1.

## Quality vocabulary

Every component carries exactly one of these states in [IMPLEMENTATION_STATUS.md](../IMPLEMENTATION_STATUS.md): `NOT STARTED`, `IMPLEMENTED`, `UNIT TESTED`, `INTEGRATION TESTED`, `DEPLOYED`, `PRODUCTION VALIDATED` or `PENDING EXTERNAL ACCESS`.
