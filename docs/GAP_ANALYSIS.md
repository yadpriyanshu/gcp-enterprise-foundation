# Gap analysis

Review of the master engineering prompt, 23 December 2026. **Resolved in design** means the documents contain an answer; none has been implemented.

## Blockers

The prompt cannot be implemented as written until these change.

| ID | Problem | Resolution | Owner | Status |
|---|---|---|---|---|
| B1 | ORG-01 expects organization creation. Google describes organizations as created automatically from a domain and documents no creation API ([source](https://docs.cloud.google.com/resource-manager/docs/creating-managing-organization)). | Organization is a customer prerequisite | Customer | Resolved in design |
| B2 | Required reviewers are unavailable on private repositories under Free, Pro and Team ([source](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)). | Enterprise Cloud | Platform team | Decided; needs purchase and a test |
| B3 | Reusable workflows cannot live in `workflows/reusable/` ([source](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)). | `.github/workflows/reusable-*.yml` | Platform team | Resolved in design |
| B4 | One plan and approval cannot cover stages whose inputs do not exist yet. | Separate customer and stage-run state machines | Platform team | Resolved in design |
| B5 | Google documents billing export setup only through the console ([source](https://docs.cloud.google.com/billing/docs/how-to/export-data-bigquery-setup)). | Manual step plus automated data check | Customer | Resolved in design |
| B6 | Bootstrap creates the trust that the pipeline depends on. | Customer administrator runs it once | Customer | Resolved in design |

## Security weaknesses

| ID | Severity | Problem | Resolution | Status |
|---|---|---|---|---|
| S1 | Critical | A monorepo is a shared boundary, contradicting section 3.1 | Repository per customer. GitHub owners remain a **residual risk**. | Decided |
| S2 | High | Mandatory controls appear as YAML switches | Removed from the schema | Resolved in design |
| S3 | High | Projects are created before organization policies | Policy baseline moved earlier | Resolved in design |
| S4 | Critical | Organization and IAM deployers can raise their own privileges | Grant limits, deny policies, alerts | Needs live testing |
| S5 | High | Plan and apply share an identity | Separate accounts | Resolved in design |
| S6 | High | Saved plans hold sensitive values in cleartext ([source](https://developer.hashicorp.com/terraform/cli/commands/plan)) | Customer bucket, short retention, redacted summary | Resolved in design |
| S7 | High | Name-based GitHub claims can be reused | Numeric IDs. The default subject format also changed for repositories created after 15 July 2026 ([source](https://docs.github.com/en/actions/reference/security/oidc)). | Needs live testing |
| S8 | High | Security scanners are an attack path | Pinning, and no credentials in scanner jobs | Resolved in design |

## Missing requirements

| ID | Gap | Proposal | Status |
|---|---|---|---|
| R1 | No IAM modules are listed for Subsystem 2 | `iam-bindings`, `service-accounts`, `workload-identity-federation` | Resolved in design |
| R2 | No location for root modules | `roots/` | Resolved in design |
| R3 | No break-glass process | Customer-held accounts, alerted and tested | Proposed |
| R4 | No rules for platform staff access or leavers | No standing access; time-limited requests | Proposed |
| R5 | No upgrade process across customers | Ringed releases by pull request | Proposed |
| R6 | No regulatory scope | Needed for residency, retention and log access | **Open** |
| R7 | No support hours, severity levels or service terms | Business decision | **Open** |
| R8 | No liability, authorization or data processing terms | Legal agreement before the first customer | **Open** |
| R9 | Budget currency not considered | Checked against the billing account | Resolved in design |
| R10 | Two-hour target ignores approval waits | Three separate measures | Resolved in design |
| R11 | Policy checks on PRs assume a real plan | Fixtures on PRs, real plans after merge | Resolved in design |
| R12 | Enforcing policies in existing organizations could break workloads | Discover, report conflicts, enforce. Dry-run mode is not available for most of the baseline | **Open:** the conflict report is not built |
| R13 | GitHub settings are outside Terraform's view | Settings set at registration and compared daily through a read-only GitHub App | Built, never run on GitHub |

## Technical and operational risks

| Risk | Effect | Mitigation |
|---|---|---|
| IAM and policy propagation delays | Intermittent failures | Bounded retries, probes, direct grants |
| Per-prefix state access may not work with backend listing | Weaker separation inside one customer | Test in M1; fall back to separate buckets |
| Saved plan carries the plan identity into apply | Apply fails or uses the wrong account | Credentials only from the environment; test in M1 |
| Dual approval is not native to one GitHub environment | Customer opt-in may not be enforced | Built as two environments, with the apply job also checking for two different people. Live test pending |
| GKE backup limits | False confidence in recovery | Covers Persistent Disk volumes only ([source](https://docs.cloud.google.com/kubernetes-engine/docs/add-on/backup-for-gke/concepts/backup-for-gke)); restore tests check data |
| Provider major versions | Unexpected replacements | Exact pins and staged upgrades |
| Terraform licence | Commercial restriction | Legal review; keep OpenTofu possible |

## Cost

| Item | Position |
|---|---|
| GitHub Enterprise Cloud | Per-user cost, required. Price to be quoted. |
| Security Command Center | Standard tier has no charge and is the default. Premium subscriptions start at $15,000 a year ([source](https://cloud.google.com/security-command-center/pricing)). |
| GKE, NAT, log volume, cross-region transfer | Main variable costs. Measured in a test organization before any estimate is quoted. |
| Interconnect, VPC Service Controls effort, hub-and-spoke | Off by default |
| Test organizations | Continuous cost, controlled with scheduled clean-up and budgets |

Budgets send alerts. They do **not** cap spending.

## Scalability limits

- Hundreds of repositories make upgrades and settings drift the main workload. Generation and checks are essential, not optional.
- Scans, two a day, multiply by customers and roots. Load must be measured at 10, 50 and 200 simulated customers.
- Human approval grows with the number of customers and becomes the practical limit before compute does.
- The Git-based registry suits hundreds of customers. Thousands would justify revisiting ADR-008.
