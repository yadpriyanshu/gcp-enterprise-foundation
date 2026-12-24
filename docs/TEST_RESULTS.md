# Test results

**Nothing has been tested against GCP or GitHub.** Customer isolation, federation, approvals and recovery are unverified.

## Offline run, 23 December 2026

Run locally on macOS (Apple silicon) with `make check`, on uncommitted files on branch `docs/architecture-review`. Tools: Terraform 1.17.3, Google provider 8.12.0, Conftest 0.71.1 (OPA 1.21.1), TFLint 0.66.0, Trivy 0.77.0, Checkov 3.4.15, Python 3.12.

| Check | Result |
|---|---|
| Python tests | 479 passed. They include the plan, apply, scan and verification logic and the hierarchy, org-policy, projects, iam, audit-kms, networking, security, monitoring, finops, gke and backup roots, run with real Terraform and policies against a local fake Google Cloud. |
| Terraform tests with mocked providers | 111 passed: backup module 3, backup root 1, cluster module 4, node pool module 2, gke roots 4, budgets module 4, billing export module 1, finops root 2, alerting module 4, dashboards module 2, monitoring root 2, security service modules 8, security root 3, network modules 12, networking roots 4, bootstrap 1, service accounts 4, state backend 10, federation 6, hierarchy module 5, policies module 4, hierarchy root 2, org-policy root 1, project module 4, projects root 2, grants module 5, iam root 1, log module 4, key module 5, audit-kms root 1 |
| Registration requests against GitHub's published API description | 371 requests of 40 kinds. All match except one undocumented field, `can_admins_bypass`. This was a single check, not part of `make check` |
| Policy unit tests | 129 passed |
| Policies against a genuine offline plan | 13 cases behaved as expected: 1 compliant, 10 violations, the first bootstrap run, and a comparison of the access that bootstrap grants with what the scan expects |
| Policy names against the provider schema | 66 types and 190 attributes exist |
| Lint, formatting and types | Passed |
| Trivy, Checkov, secret scan, workflow lint | No open findings. Fifteen scanner rules are suppressed, with reasons in the code. Two linter messages about new GitHub syntax are ignored. |
| Installer given a wrong checksum | Refused and installed nothing |
| Setup action script | Ran from a clean copy on macOS, outside GitHub |

The GitHub workflows passed linting but have **never run**. Folders have been created, renamed and recovered after a partial failure through the pipeline. Organization policies have been set, adopted, lifted by exception and restored. Projects have been created with billing, liens and APIs. Access has been granted and removed. Audit log collection and keys have been set up, and retention extended and locked. Networks have been built, shared, changed and recovered after a failed firewall step. No traffic was sent. Security findings, secrets and image repositories have been set up, access withdrawn, and the stage recovered after Security Command Center was not active. Alerts, their addresses and a dashboard have been set up, an address replaced, and the stage recovered after a metric was not recognized. The alert patterns were compared with event names from Google's documentation. A budget and the dataset for cost data have been created, changed and recovered after a wrong currency and missing access. Clusters have been built, resized, refused without image rules, and rebuilt after a failed creation. No node started and no workload ran. Backup plans have been created, changed and recovered after missing key access. **No backup was made and nothing was restored.** Folders were renamed and deleted outside Terraform, and the scan told that apart from configuration that was not deployed. The checks of the live organization ran against made-up search results, so nothing shows yet that Google answers in the same form. A customer was registered, interrupted at six points and finished again, in an imitation of GitHub. Each of 33 weakened settings was found there. A foundation was verified against imitated measurements, and each service that was switched off made it fail. No real log entry was involved, no alert has fired, no cost data was exported and no email was sent. All of this ran only in an imitation written for these tests. It cannot show how GCP handles permissions, delays or quotas. The Linux tools have not been installed or tested.

## Defects these checks found, now fixed

| Found by | Defect |
|---|---|
| Mocked Terraform test | Impersonation grants used keys unknown until apply, so the first bootstrap would have failed |
| Provider schema | One approved resource type does not exist in the main Google provider |
| Checkov | The identity project did not record Data Access logs, so token exchanges would have gone unseen |
| Design review while building | The retention policy on records would have blocked updates to interface files |
| Pipeline test with real Terraform | Terraform writes an empty state on first use, so read-only plan accounts would have failed on every root |
| Pipeline security review | A `conftest.toml` in the customer repository interfered with the policy check |
| Google documentation, while building the hierarchy | Creating a folder grants Folder Admin, which would have given the organization deployer control over access |
| Pipeline test with real Terraform | The provider shortens policy names once they exist, so the baseline check would have blocked every run after the first |
| Google documentation, while building policies | The design relied on dry-run mode, which most of the baseline does not support |
| Provider source, while building projects | Bootstrap did not enable the Service Usage API, so creating projects would have failed |
| Google documentation, while building projects | The organization deployer needed a role of its own to maintain projects, or it would have depended on being Owner |
| Google documentation, while building access | A condition holds at most 10 roles, and two roles in the access design could have exposed secrets or allowed decryption |
| Google documentation, while building audit logging | Security admins had a role that cannot read the audit log bucket |
| Google documentation, while building keys | The design assumed keys cannot be deleted. They now can, so deployers are denied it |
| Google documentation, while building networking | The networking account could not have attached projects, because it had no access on their folders |
| Terraform test without its mock | **The test tried to call Google with the developer's saved login.** It happened in two runs. Google's login service refused the expired login both times, so no request to create anything was accepted. With a valid login, it would have tried to create a network in a project with a made-up example name. Tests now have no usable login and no network |
| Pipeline test, security stage | The new access rule accepted the first run but would have blocked every later one, because the provider changes how it stores names |
| Terraform check | A root that could not start made the check fail without naming it |
| Review while building security | `vpc_service_controls: true` was accepted and did nothing. It is now rejected |
| Google documentation on quota projects | Bootstrap had not enabled the logging, key and DNS APIs in the identity project, which Google may require |
| Google documentation, while building monitoring | The threat model relied on alerts for rejected token exchanges, which Google does not log |
| Google documentation, while building monitoring | The observability account could not have created log metrics or seen other projects' metrics |
| Google documentation, while building costs | The design created report views, which would have needed a pipeline that can read cost data |
| Google documentation, while building costs | Google does not support billing export in every region, including one of the two in our example |
| Pipeline test, finops stage | The provider hides the default budget period in a plan, so the new cost rule would have blocked every run |
| Security review of the cluster stage | A cluster could have been built before its image rules existed, and would have accepted any image without a warning |
| Google documentation, while building clusters | The IAM deployer could have used Service Account User to act as other accounts. Only the gke account may now use that role |
| Google release notes, while building clusters | Clusters that start without a node pool need a version that the Stable channel does not offer yet |
| Google's role reference, while building backups | The planned role for the backup pipeline could have deleted backups and restored over a running cluster |
| Security review of the backup stage | Asking for another backup region later would have cut existing backups off from their key |
| Review while building backups | One stopped backup plan could have hidden behind another that still worked, without an alert |
| Google documentation, while building scans | One scan a day, as designed, could not have been watched: an alert notices at most about a day of silence |
| Review while building scans | An alert could have been turned into one that fires on silence, and still passed the policy check |
| Policy check on the real bootstrap plan | The first version gave the verifier a role on the identity project, which our own rules do not allow. The permission moved into its custom role |
| Review while building scans | Access for single people and the leftover Owner role were not looked for, although the design relied on it |
| GitHub documentation, while building registration | A read-only check cannot see who may bypass the branch rules, so it would have passed without checking that. It now reports each bypass |
| GitHub's API description | One setting is undocumented and could have stopped registration. It now continues and reports the setting |
| Review while building registration | A new customer's scans would have failed twice a day until bootstrap was finished |
| Workflow lint | The framework commit was read where GitHub does not allow it, so the workflows would not have started |

## Named scenarios

| State | Scenarios |
|---|---|
| UNIT TESTED | NET-01 |
| Offline half UNIT TESTED, live half pending | IAM-01, IAM-02, SEC-01, SEC-02, ORG-02, DR-02, NET-02, GKE-01, GKE-02, BAK-01, OBS-01, FIN-01 |
| PENDING EXTERNAL ACCESS | The other 7 |

Details are in the [testing architecture](testing/testing-architecture.md#named-scenarios).
