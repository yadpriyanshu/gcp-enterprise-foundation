# Testing architecture

**Status:** the static, unit and policy layers exist for the parts built so far. See [TEST_RESULTS.md](../TEST_RESULTS.md). Nothing has been tested against GCP.

## Layers

| Layer | Tools | Needs GCP | Runs | Proves |
|---|---|---|---|---|
| Static | `terraform fmt`, `validate`, TFLint, Checkov, Trivy, Ruff, mypy | No | Every PR | Code is well-formed and has no known bad patterns |
| Unit | `terraform test` with mocked providers, pytest | No | Every PR | Module logic and Python behaviour |
| Contract | JSON Schema, interface fixtures | No | Every PR | Producers and consumers agree |
| Policy | OPA tests, Conftest on plan fixtures | No | Every PR | Violations are caught, valid plans pass |
| Integration | Real applies in a test organization | One organization | Nightly and before release | GCP accepts the configuration |
| Isolation | Negative access tests | **Two organizations** | Before release and on a schedule | Customers cannot reach each other |
| Recovery | Timed restores | One organization | Before release and quarterly | Backups work, with measured RPO and RTO |
| Failure | Interrupted applies | One organization | Before release | Safe reconciliation |
| End-to-end | Full onboarding | One organization | Before release | The complete path works |

**No way out:** Terraform tests run with a dummy login and a closed proxy. A test whose mock is missing fails instead of calling Google with a developer's own login.

**Real plans without GCP:** the bootstrap root can be planned with a dummy token and networking blocked. Policies are tested against that genuine plan and against copies with one deliberate violation each. This tests how policies read a plan, not how GCP behaves.

**Pipeline without GCP or GitHub:** tests run the real plan and apply logic, with real Terraform and policies, against a small imitation of Cloud Storage and of the folder, organization policy, project, billing, service, access, logging, key, network, DNS, findings, messaging, secret and image registry APIs on localhost. Terraform is set to use only a local provider copy, and all other traffic goes to a closed port. The imitation refuses state writes while planning, as GCP should.

A mocked `terraform test` never counts as evidence that GCP enforces something.

Public pull requests never trigger tests that use GCP. Those run from the default branch, in their own organization, under a budget alert.

## Policy test rules

Every mandatory policy needs at least four fixtures: compliant, violating, **unknown value** and valid exception. Policies also need tests for resources inside nested modules, for updates and replacements as well as creations, and for expired exceptions.

| Result | Mandatory policy | Advisory policy |
|---|---|---|
| Pass | Continue | Continue |
| Violation | Block | Warn |
| Unknown value | Block and name the attribute | Warn |
| Policy error or missing input | Block | Block |

Some values, such as generated IDs, are always unknown before apply. Rules test the attribute that expresses the risk and avoid unrelated ones. Where the risk itself is unknown until apply, the change must be split into two stages.

### Required detections

The backstop column says what stops the same risk if a change bypasses Terraform, for example in the console. **Built** means a constraint in [controls.yaml](../../baselines/controls.yaml) or a resource in a root sets it. **Not built** means only the policy check and the scan cover the risk.

| # | Detects | Backstop outside Terraform | Status |
|---|---|---|---|
| 1 | Public IAM grants | Domain-restricted sharing | Built |
| 2 | Excessive Owner permissions | None; compliance scan | Scan only |
| 3 | Unapproved regions | Resource locations | Built |
| 4 | Missing required labels | None; compliance scan | Scan only |
| 5 | Public storage buckets | Public access prevention | Built |
| 6 | Insecure firewall ingress | Network firewall policy evaluated before classic rules; serial port access, external IPs, VPC peering and external load balancers restricted | Built, at network level. Hierarchical firewall policies on folders are not built |
| 7 | Service account key creation | Key creation and upload disabled | Built |
| 8 | Unencrypted sensitive resources (no customer-managed key where required) | CMEK constraints | Not built; the services that must use CMEK are not decided |
| 9 | Public GKE control plane | Custom constraint | Not built |
| 10 | Missing Workload Identity | Custom constraint | Not built |
| 11 | Missing deletion protection | None; drift scan, for managed resources | Scan only |
| 12 | Unapproved resource types | Restricted services | Not built |

GCP encrypts stored data by default, so rule 8 checks for a customer-managed key where the data classification calls for one.

## Named scenarios

`PENDING EXTERNAL ACCESS` means the scenario needs a real GCP organization, or GitHub Enterprise, that does not exist yet.

| ID | Scenario | Evidence needed | Milestone | Status |
|---|---|---|---|---|
| ORG-01 | Organization **discovered and validated** (reworded: creation has no documented API) | Discovery report from a real organization | M2 | PENDING EXTERNAL ACCESS |
| ORG-02 | Repeat provisioning | Second plan shows no changes | M2 | Offline half UNIT TESTED for the hierarchy, policies, projects, access, audit logs, keys, networks and security services; rest PENDING EXTERNAL ACCESS |
| IAM-01 | Public IAM grant rejected | Policy test, then a denied API call | M1, M2 | Offline half UNIT TESTED; rest PENDING EXTERNAL ACCESS |
| IAM-02 | Service account key creation rejected | Policy test, then a denied API call | M1, M2 | Offline half UNIT TESTED; rest PENDING EXTERNAL ACCESS |
| NET-01 | Overlapping CIDR rejected | Validator tests, including external ranges | M1 | UNIT TESTED |
| NET-02 | Shared VPC provisioned | Service project uses an allowed subnet and is refused another | M3 | Offline half UNIT TESTED; use of a subnet needs GCP |
| SEC-01 | Public bucket rejected | Policy test, then a denied API call | M1, M3 | Offline half UNIT TESTED; rest PENDING EXTERNAL ACCESS |
| SEC-02 | Mandatory organization policy cannot be disabled | Schema rejects it, and the deployer's change is refused or detected | M2 | Offline half UNIT TESTED; the scan also finds changed and overriding policies |
| GKE-01 | Private regional cluster created | Cluster settings read from the API; public access fails | M5 | Offline half UNIT TESTED: a public address is refused. Live half pending |
| GKE-02 | Workload identity enforced | A pod receives its own identity, not the node's | M5 | Offline half UNIT TESTED: weaker settings are refused. Live half pending |
| OBS-01 | Audit event reaches central logging | A unique test event found in the audit bucket, with delay recorded | M2 | The check is UNIT TESTED; the event itself is PENDING EXTERNAL ACCESS |
| FIN-01 | Billing export configured | Recent rows present in the dataset, not just that the dataset exists | M4 | The check is UNIT TESTED; the data itself is PENDING EXTERNAL ACCESS |
| BAK-01 | Backup plan created | A completed backup, not only a plan | M5 | Plan UNIT TESTED; backup PENDING EXTERNAL ACCESS |
| BAK-02 | Workload restored | Known data matches after restore into a separate cluster | M5 | PENDING EXTERNAL ACCESS |
| ISO-01 | Customer A cannot read customer B's state | Denied, with a positive control | M1 | PENDING EXTERNAL ACCESS |
| ISO-02 | Customer A cannot impersonate customer B's identity | Denied, with a positive control | M1 | PENDING EXTERNAL ACCESS |
| CICD-01 | Unapproved production deployment blocked | Apply never starts; self-approval refused | M1 | PENDING EXTERNAL ACCESS |
| CICD-02 | Stale plan rejected | Rejected separately for age, commit, digest and state change | M1 | PENDING EXTERNAL ACCESS |
| DR-01 | State recovery validated | Restored version gives an empty plan; time recorded | M1 | PENDING EXTERNAL ACCESS |
| DR-02 | Partial deployment reconciled | Interrupted apply finishes through a new plan with no duplicates | M6 | Offline half UNIT TESTED for the hierarchy; rest PENDING EXTERNAL ACCESS |

IAM-01, IAM-02 and SEC-01 have an offline half that can begin in M1. They count as complete only when both halves pass.

## Test organizations

Two are required, on separate domains with separate billing, named as test environments and holding no customer data. Folder and project deletion has a recovery period, so tests use unique names and a cleanup job reports leftovers. Destructive tests never run in a customer organization.

## Evidence

Every result in [TEST_RESULTS.md](../TEST_RESULTS.md) records the scenario, commit, tool versions, environment, time, outcome and a link to the run. A skipped test is recorded as skipped. A test that has never failed on purpose is not trusted until it has been shown to fail against a deliberate violation.
