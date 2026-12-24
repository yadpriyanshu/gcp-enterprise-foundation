# Dependency graph

**Status:** the resolver is implemented and unit tested, and pipelines enforce rule 6 through published interface files. No stage has been deployed.

## Graph

```mermaid
flowchart LR
  S0[0 Discovery] --> S1[1 Bootstrap]
  S1 --> S2[2 Hierarchy]
  S2 --> S3[3 Policy baseline]
  S3 --> S4[4 Projects and billing]
  S4 --> S5[5 IAM]
  S5 --> S6[6 Audit logging and KMS]
  S6 --> S7[7 Networking]
  S6 --> S8[8 Security services]
  S8 --> S9[9 Monitoring]
  S4 --> S10[10 FinOps]
  S5 --> S10
  S7 --> S11[11 GKE, optional]
  S8 --> S11
  S11 --> S12[12 Workload backup, optional]
  S7 --> S13[13 Verification]
  S8 --> S13
  S9 --> S13
  S10 --> S13
  S12 --> S13
  S13 --> S14[14 Continuous compliance]
```

## Stages

| # | Stage | Terraform root | Identity | Needs | Produces |
|---|---|---|---|---|---|
| 0 | Discovery | none | Customer admin, read-only | Signed authorization | Inventory and conflict report |
| 1 | Bootstrap | `bootstrap` | Customer admin, once | 0 | State buckets, federation, deployment accounts |
| 2 | Hierarchy | `hierarchy` | `organization` | 1 | Folder IDs |
| 3 | Policy baseline | `org-policy` | `organization` | 2 | Enforced constraints |
| 4 | Projects and billing | `projects` | `organization` | 3 | Project IDs, enabled APIs |
| 5 | IAM | `iam` | `iam` | 4 | Group access, access for later deployers |
| 6 | Audit logging and KMS | `audit-kms` | `security` | 5 | Audit sinks, key IDs |
| 7 | Networking | `networking` | `networking` | 6 | Network and subnet IDs |
| 8 | Security services | `security` | `security` | 6 | SCC, secrets, registry settings |
| 9 | Monitoring | `monitoring` | `observability` | 6, 8 | Alerts, dashboards |
| 10 | FinOps | `finops` | `finops` | 4, 5 | Budget, export dataset |
| 11 | GKE | `gke/prod`, `gke/nonprod` | `gke` | 7, 8 | Cluster IDs |
| 12 | Workload backup | `backup` | `backup` | 11, or another protected workload | Backup plans |
| 13 | Verification | none | Read-only verifier | All selected stages | Evidence report |
| 14 | Compliance | none | Plan accounts and the read-only verifier | 13 | Scheduled findings. The scan already works from the first deployed stage onwards |

## Changes from the prompt

- **Policy baseline moves before projects.** Otherwise new projects briefly exist without controls such as blocking default networks.
- **Audit logging and KMS move before networking.** Later changes are then captured centrally, and keys exist before anything needs them.
- **Monitoring also needs security services,** because it alerts on the findings that stage publishes.
- **FinOps also needs IAM,** because its deployer receives access in stage 5.
- **Federation joins bootstrap.** The pipeline cannot run without it.

Cloud Audit Logs records administrative activity by default from the start. Stage 6 adds central routing and protected retention. Data Access logging is switched on during bootstrap.

## Resolver rules

1. Reject cycles, unknown stages and duplicate stage names.
2. An optional stage that is switched off counts as satisfied. An optional stage that **failed** does not.
3. Reject a configuration that enables a stage but disables something it needs.
4. Run stages in parallel only when every dependency has succeeded and their roots and identities differ. Stages 7 and 8 qualify, as do 9 and 11, and 10 once 5 has finished.
5. After a failure, finish stages already running, start nothing downstream, and report what is blocked.
6. An update runs the changed stage plus any downstream stage whose input values changed.
7. Decommissioning uses the reverse order and needs separate approval for each destructive stage.

## Retry behaviour

| Failure | Class | Action |
|---|---|---|
| Permission denied shortly after an IAM change | Retryable | Back off for a bounded period, then fail with the missing permission named |
| API reported as not enabled just after enabling | Retryable | Same |
| Service agent does not exist yet | Retryable | Same, after requesting its creation |
| Quota or regional capacity exhausted | Needs a person | Stop and report the quota |
| State lock held | Needs a person if old | Wait briefly, then report the holder. Never force-unlock automatically. |
| Organization policy violation | Not retryable | Stop |
| Apply failed part way | Needs a new plan | Plan again from current state, review, apply |

Google states that IAM changes typically take about 2 minutes and may exceed 7, while group membership changes can take hours ([source](https://docs.cloud.google.com/iam/docs/access-change-propagation)). Deployment accounts therefore receive access directly, never through groups. Retry applies to plan and verification. A failed apply is never blindly re-run, because its saved plan no longer matches the state.

## Two-hour target

| Measure | Starts | Ends |
|---|---|---|
| Pipeline time (the target) | All prerequisites pass | Verification succeeds, minus approval waits |
| Approval wait | Plan ready | Decision recorded |
| Total elapsed time | Registration | Customer active |

Approval at every stage would dominate elapsed time. During first onboarding, parallel stages can be reviewed in one sitting, but each plan still gets its own digest and approval record. No duration has been measured yet.
