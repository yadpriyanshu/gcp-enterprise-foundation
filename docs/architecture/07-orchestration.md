# Orchestration

**Status:** `customer validate`, `deploy order`, `customer register` and the `registry`, `pipeline` and `scan` commands are implemented and unit tested. The workflows have never run on GitHub. Everything else is proposed.

## Scope of `foundationctl`

It validates configuration, orders stages, starts GitHub workflows, and reports. It does **not** create GCP resources, hold customer credentials or run a server. If a feature needs to know how a GCP resource is configured, it belongs in Terraform.

| Command | Effect | GCP access |
|---|---|---|
| `customer validate <file>` | Steps 1 to 3 of validation | None |
| `customer register <file>` | Prepares the customer repository with its settings, and opens a pull request to the registry. Changes nothing without `--apply` | None |
| `registry validate`, `registry check` | Check the list of customers, and compare the GitHub settings of their repositories | None |
| `deploy order <file>` | Shows the stage order for a configuration | None |
| `deploy plan --customer X` | Starts plan workflows for ready stages | None locally |
| `deploy apply --customer X` | Starts apply for an existing plan, which still waits for approval | None locally |
| `customer status --customer X` | Reads the registry and GitHub run status | None |
| `scan context`, `scan drift`, `scan report` | Used by the scan workflow. Compare each root with GCP, search the live organization and report | Read-only, in GitHub |
| `customer decommission --customer X` | Starts the staged offboarding process | None locally |

The operator's GitHub access decides which customers they can act on. The tool adds no parallel permission system.

## Plan and apply

One GitHub run plans a root, waits for approval and applies that exact plan.

```mermaid
sequenceDiagram
  participant P as Plan job
  participant B as Customer buckets
  participant R as Reviewer
  participant A as Apply job
  P->>B: Read state and earlier roots' interfaces
  P->>P: Plan, then check policies
  P->>B: Store plan and manifest
  P->>R: Show addresses, actions and digest
  R->>A: Approve the environment
  A->>A: Confirm independent approval, then sign in
  A->>B: Fetch the plan and compare the digest
  A->>A: Check commit, age and policies again
  A->>B: Claim the plan, then apply it
  A->>A: Plan again, which must show no changes
  A->>B: Publish interface and record
```

| Check before applying | Stops |
|---|---|
| Manifest digest, passed through GitHub and not the bucket | A plan swapped in storage |
| Customer, root, commit, framework commit and run ID | A plan from elsewhere |
| Age under 24 hours, and Terraform's own state check | An outdated plan |
| A `started.json` record that can be created only once | Using a plan twice |
| First run attempt only | Reusing an earlier approval |
| Approval history of the run | A missing or unprotected environment |
| Approver is not the author or the person who started it | Self-approval |

**Why approval is checked twice:** GitHub creates a missing environment on first use, with no reviewers. Relying on the environment alone would let an apply run unapproved after a naming or setup mistake.

**Order between stages:** a plan needs the published interface of every earlier root. A missing one means that stage has not succeeded.

If a runner dies during apply, only `started.json` exists. That is the sign of an interrupted run, and the state may still be locked.

## Scan

The [scan workflow](../../.github/workflows/reusable-scan.yml) plans every root with its plan account, then searches the organization with the verifier. The design is in [drift and compliance](09-operational-considerations.md#drift-and-compliance).

- It tells drift from configuration that is merged but not deployed. Only drift counts as a finding.
- It saves the plan's values in the customer's plans bucket, without a file that could be applied.
- An expired exception blocks deployments but not scans, which report it.

## Verification

The [verify workflow](../../.github/workflows/reusable-verify.yml) is stage 13. The [runbook](../runbooks/verification.md) lists its checks.

- **It looks for effects, not settings.** The scan already compares settings. Verification asks whether something happened that only a working service can cause.
- **It reads measurements, never content.** The verifier can see that logs, cost data and backups arrive, but cannot read any of them.
- What cannot be checked is reported as unknown, and never counts as success.
- It runs by hand, because the first cost data and backups can take a day.

## Components

`cli`, `config`, `schema`, `dependency_graph`, `deployment`, `github`, `registry`, `reporting`, `compliance`. The prompt also suggests `state` and `recovery`; both are left out until a feature needs code beyond Terraform and the runbooks.

## Registration

The operator runs it with their own GitHub sign-in, so no standing identity can create or change customer repositories. The steps are in the [onboarding runbook](../runbooks/customer-onboarding.md).

- Everything that could stop it is checked before the first change.
- Each step first looks at what exists, so an interrupted run is finished by repeating it.
- It refuses a repository with unknown content, a framework commit that is not on `main`, and a checkout with uncommitted changes.
- The first commit does not pass through a pull request. It cannot be deployed, because every deployment needs a reviewed change.

## Metadata without a database

- **Registry repository:** one file per customer with its ID, repository ID, framework version, lifecycle state and support contacts.
- **Deployment records:** written to the customer's own records bucket.
- **Status collection:** a scheduled job uses a read-only GitHub App to pull run status and sanitized summaries.

**Why no database:** hundreds of customers with a few runs a day is a small, append-mostly dataset, and Git already gives review and history. Revisit when status queries become slow, or registry changes regularly conflict.

## Two state machines

The prompt combines the customer's lifecycle with a single deployment. They are separate, because a customer has many stage runs and later stages cannot be planned until earlier ones exist.

### Customer lifecycle

```mermaid
stateDiagram-v2
  [*] --> REGISTERED
  REGISTERED --> VALIDATED: configuration and prerequisites pass
  VALIDATED --> BOOTSTRAPPED: customer admin completes bootstrap
  BOOTSTRAPPED --> ONBOARDING: first stage starts
  ONBOARDING --> ACTIVE: verification succeeds
  ACTIVE --> SUSPENDED: access paused
  SUSPENDED --> ACTIVE: access restored
  ACTIVE --> DECOMMISSIONING: offboarding approved
  SUSPENDED --> DECOMMISSIONING: offboarding approved
  DECOMMISSIONING --> DECOMMISSIONED: handover confirmed
  DECOMMISSIONED --> [*]
```

### Stage run

```mermaid
stateDiagram-v2
  [*] --> REQUESTED
  REQUESTED --> PLANNING
  PLANNING --> POLICY_BLOCKED: mandatory policy fails
  PLANNING --> RETRYABLE: transient error
  PLANNING --> SUCCEEDED: no changes
  PLANNING --> AWAITING_APPROVAL: plan stored
  AWAITING_APPROVAL --> REJECTED: reviewer declines
  AWAITING_APPROVAL --> STALE: plan expires
  AWAITING_APPROVAL --> APPROVED
  APPROVED --> STALE: checks fail
  APPROVED --> PROVISIONING
  PROVISIONING --> VERIFYING
  PROVISIONING --> FAILED: apply error
  VERIFYING --> SUCCEEDED
  VERIFYING --> FAILED: check fails
  RETRYABLE --> PLANNING: bounded retry
  RETRYABLE --> FAILED: retries exhausted
  SUCCEEDED --> [*]
  POLICY_BLOCKED --> [*]
  REJECTED --> [*]
  STALE --> [*]
  FAILED --> [*]
```

A failed or stale run is final. Recovery is a **new** run with a new plan and approval. A partially failed apply therefore stays visible in the history.

## Deployment record

| Group | Fields |
|---|---|
| Identity | `deployment_id`, `customer_id`, `root` |
| Source | Customer repo commit, framework version and commit. These two commits fix the configuration, tools, providers, modules and policies. |
| People | Requesting actor, approvers |
| Plan | SHA-256 digest, creation time, changed addresses and actions |
| Execution | GitHub run ID, time of each record |
| Outcome | Final state, sanitized error |

**Idempotency:** each plan can be applied once. Repeating a completed request creates a new run, which normally reports no changes.

## Decommissioning

1. Written authorization naming the scope.
2. Choose handover (default) or deletion.
3. Export state, records, configuration and documentation to the customer.
4. **Handover:** remove the platform team's federation provider and deployment access; infrastructure keeps running.
5. **Deletion:** remove stages in reverse order, each with its own approval. Backups and audit logs stay until their retention ends.
6. Prove that platform access now fails, then archive the repository.

## Operational reporting

| Metric | Source | Shown across customers |
|---|---|---|
| Registered and active customers | Registry | Yes |
| Success rate, duration, failed stages | Run status | Yes |
| Policy violations, drift, SCC findings | Scan summaries | Counts only |
| Backup failures, recovery test results | Scan summaries | Status only |
| Budget alerts, critical incidents | Customer notifications | Only with customer authorization |

Per-customer reports carry the detail and stay in the customer's organization. The shared view never contains resource names, findings text or log content.
