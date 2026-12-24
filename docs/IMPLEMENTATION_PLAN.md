# Implementation plan

> **Authorized:** the offline part of M1, the hierarchy, org-policy, projects, iam and audit-kms roots from M2, the networking and security roots from M3, the monitoring and finops roots and the scans from M4, and the gke and backup roots from M5. Later milestones and any work that needs GCP or GitHub Enterprise still need approval.

## Milestones

Each ends with formatting, validation, tests, a security review and updated records.

| Milestone | Prompt sprint | Scope |
|---|---|---|
| M0 External gates | None | Access, licences, legal review |
| M1 Secure delivery path | 1, parts of 4, 7, 8 | Repositories, toolchain, schemas, resolver, policy tests, bootstrap, plan and apply |
| M2 Organization | 2, part of 4 | Hierarchy, policies, projects, billing, IAM, audit logging, KMS |
| M3 Network and security | 3, 4 | Shared VPC, NAT, firewall, DNS, security services |
| M4 Operations | 5, 6 | Monitoring, FinOps, drift and compliance scans |
| M5 Workloads | 5, 6 | GKE and backup |
| M6 Hardening | 8 | Full onboarding, failure tests, upgrades, offboarding |

**Why M1 is larger than Sprint 1:** every later stage passes through validation, policy checks and isolation. Finding an isolation flaw in Sprint 8 would force a redesign.

## Entry and exit criteria

### M0 External gates
- **Exit:** GitHub Enterprise Cloud active. Two test organizations with separate domains and billing. Terraform licence reviewed. Named approvers and security reviewer. The open decisions in [NEXT_STEPS.md](NEXT_STEPS.md) answered.

### M1 Secure delivery path
- **Entry:** implementation approved. Offline work can start before M0 finishes.
- **Offline slices:** toolchain and PR checks; schemas and validation; dependency resolver; policy library with fixtures; bootstrap modules with mocked tests.
- **Live slices:** bootstrap; federation; plan and apply; isolation tests.
- **Exit:** unit and policy tests pass. NET-01, CICD-01, CICD-02, ISO-01, ISO-02 and DR-01 pass, the last five in real environments. The four M1 risks in the gap analysis are settled: prefix access, plan identity, dual approval and federation conditions.
- **Without test organizations:** M1 stays incomplete.

### M2 Organization
- **Entry:** M1 complete.
- **Exit:** ORG-01, ORG-02, IAM-01, IAM-02, SEC-02 and OBS-01 pass. An existing project is adopted without replacement.

### M3 Network and security
- **Entry:** M2 complete.
- **Exit:** NET-02 and SEC-01 pass. Production cannot reach non-production.

### M4 Operations
- **Entry:** M2 complete. It can overlap M3.
- **Exit:** FIN-01 passes. Deliberate drift and an unmanaged public resource are both detected.

### M5 Workloads
- **Entry:** M3 complete.
- **Exit:** GKE-01, GKE-02, BAK-01 and BAK-02 pass. Recovery time and data loss are measured.

### M6 Hardening
- **Entry:** M4 and M5 complete.
- **Exit:** DR-02 passes. Onboarding, upgrade and decommissioning are completed from end to end. Provisioning time is measured, runbooks are exercised by someone who did not write them, and an independent security review is complete.

## Schedule

The prompt's 12 to 16 weeks assumed eight sprints. That range has not been validated for this plan: team size is unknown, and M0 depends on third parties. Re-estimate after the first M1 slices.

## Documentation deferred

| Document | Written in |
|---|---|
| Deployment runbook, state recovery runbook | M1. The [onboarding runbook](runbooks/customer-onboarding.md) is written |
| Policy reference, module READMEs | With each module, from M1 |
| Incident response guide | M4. The [drift runbook](runbooks/drift.md) is written |
| GKE and Cloud SQL recovery runbooks | M5 |
| Decommissioning procedure | M6 (outline in [orchestration](architecture/07-orchestration.md#decommissioning)) |
| Practical Terraform, Python and workflow examples | With the code they describe |
