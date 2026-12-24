# Threat model

**Status:** design-stage analysis. No control below has been implemented or tested.
**Method:** STRIDE across trust boundaries. Review at every milestone and after any incident.

## Trust boundaries

```mermaid
flowchart LR
  subgraph TB1[Boundary 1: untrusted]
    EXT[External contributors, packages, internet]
  end
  subgraph TB2[Boundary 2: Platform GitHub organization]
    FW[Framework repo]
    CR[Customer repo]
    RUN[Ephemeral runner]
  end
  subgraph TB3[Boundary 3: customer GCP organization]
    WIF[Federation provider]
    subgraph TB4[Boundary 4: bootstrap folder]
      ST[(State and plans)]
      DA[Deployment accounts]
    end
    WL[Networks, workloads, logs, backups]
  end
  OTHER[Any other customer organization]
  EXT -->|pull request, dependency| FW
  FW -->|pinned release| CR
  CR --> RUN
  RUN -->|OIDC token| WIF
  WIF --> DA
  DA --> ST
  DA --> WL
  RUN -. must always fail .-> OTHER
```

## Assets

| Asset | Why it matters | Boundary |
|---|---|---|
| Terraform state and plans | May hold sensitive values and a full resource map | 4 |
| Federation configuration | Decides who may become a deployer | 4 |
| Deployment accounts | Can change the customer's organization | 4 |
| GitHub repositories | Source of every change | 2 |
| Customer configuration | Reveals network and organization layout | 2 |
| KMS keys | Loss makes data unreadable | 3 |
| Audit logs, backups | Evidence and last line of recovery | 3 |
| GKE workloads, billing data | Customer operations and commercial data | 3 |

## STRIDE summary

| Category | Main threats |
|---|---|
| Spoofing | T1, T3 |
| Tampering | T2, T7, T8, T9, T13, T14 |
| Repudiation | T9, T13 |
| Information disclosure | T5, T6, T11 |
| Denial of service | T10, T12 |
| Elevation of privilege | T1, T3, T4, T11 |

## Threats

### T1 Compromised GitHub account

- **Threat actor:** external attacker using stolen credentials, or a malicious insider.
- **Asset:** customer repositories and, through them, deployment accounts.
- **Attack vector:** merge a harmful change and approve it, or change repository protections as an owner.
- **Trust boundary:** 2 to 3.
- **Impact:** critical. An organization **owner** could reach every customer.
- **Preventive control:** SSO, hardware-backed MFA, very few owners, separate author and approver, no administrator bypass, optional customer approver.
- **Detective control:** a daily comparison of repository settings with the baseline, including each bypass of the branch rules; GitHub audit log streamed outside GitHub, with alerts on changes to owners.
- **Corrective action:** the customer disables its federation provider, which needs no action by the platform team. Then revoke sessions and review recent runs.
- **Residual risk:** **high.** Two colluding people, or one owner who weakens protections, can still reach customers. Organization policies limit the damage, and required customer approval lowers the risk only if GitHub settings stay intact.

### T2 Malicious pull request

- **Threat actor:** external contributor, or a compromised developer account.
- **Asset:** pipeline integrity and credentials.
- **Attack vector:** a change to a workflow, script or Terraform data source that runs during validation.
- **Trust boundary:** 1 to 2.
- **Impact:** high.
- **Preventive control:** pull request jobs receive no cloud credentials; `pull_request_target` is banned; code owners review workflows; the federation condition requires the default branch.
- **Detective control:** policy tests on workflow files; alerts on unexpected token requests.
- **Corrective action:** close the request, block the account, review the runs.
- **Residual risk:** medium. A subtle change can still pass human review.

### T3 Unauthorized federation

- **Threat actor:** any GitHub user, since GitHub uses one token issuer for all tenants.
- **Asset:** deployment accounts.
- **Attack vector:** a token from another repository, or a re-registered organization or repository name.
- **Trust boundary:** 2 to 3.
- **Impact:** critical.
- **Preventive control:** match numeric owner and repository IDs, branch and environment; trust only the framework's four reusable workflows at the exact commits or release tags in `framework_refs`, not any workflow of the framework; one provider per pool; block new providers by organization policy. Each plan account is reachable only from its own function's plan environment.
- **Detective control:** alerts on any change to the provider. Google does not log exchanges that fail because of a wrong token, so rejected attempts cannot raise one ([source](https://docs.cloud.google.com/iam/docs/audit-logging/examples-workload-identity)).
- **Corrective action:** disable the provider, correct the condition, review audit logs.
- **Residual risk:** low if negative tests pass. Untested today.

### T4 Service account overprivilege

- **Threat actor:** anyone who gains control of a deployment job.
- **Asset:** the whole customer organization.
- **Attack vector:** the IAM or organization deployer grants itself more access.
- **Trust boundary:** inside 3.
- **Impact:** critical.
- **Preventive control:** separate plan and apply accounts for each of nine functions, with organization policies split from the organization deployer; conditions limiting which roles may be granted, and where, through the `foundation-role` tag that only the organization deployer may attach; deny policies protecting the bootstrap folder and every deployment account; the organization deployer denied the work of other functions; no Owner or Editor.
- **Detective control:** alerts on any organization-level grant; regular IAM recommender review.
- **Corrective action:** remove the grant, disable the account, plan again from known-good code.
- **Residual risk:** **medium to high.** These two deployers are powerful by nature. They cannot be made ordinary, only constrained and watched.

### T5 Cross-customer state access

- **Threat actor:** a compromised customer A pipeline, or a mistaken operator.
- **Asset:** customer B's state.
- **Attack vector:** point customer A's job at customer B's bucket or accounts.
- **Trust boundary:** 3 to another customer.
- **Impact:** critical.
- **Preventive control:** separate organizations, buckets, accounts and providers; domain-restricted sharing; customer ID checked against the plan.
- **Detective control:** access-denied events on state buckets; ISO-01 and ISO-02 run on a schedule.
- **Corrective action:** suspend both customers' pipelines, review access, notify as the contract requires.
- **Residual risk:** low inside GCP, but T1 applies because GitHub is shared.

### T6 State or plan exposure

- **Threat actor:** anyone who can read logs, artifacts or a developer's laptop.
- **Asset:** state, saved plans and plan JSON.
- **Attack vector:** a plan uploaded as an artifact, printed to a log, or committed to Git.
- **Trust boundary:** 4 to 2.
- **Impact:** high.
- **Preventive control:** plans stay in the customer's bucket; redacted summaries; no secret values in Terraform; ignore rules and push protection.
- **Detective control:** secret scanning; Data Access logs on the buckets.
- **Corrective action:** rotate exposed secrets, delete the artifact, and assume the content was read.
- **Residual risk:** medium. Some providers write sensitive attributes to state.

### T7 Malicious Terraform module or provider

- **Threat actor:** attacker controlling an upstream package.
- **Asset:** deployment accounts and state.
- **Attack vector:** code that runs during init, plan or apply.
- **Trust boundary:** 1 to 2.
- **Impact:** critical.
- **Preventive control:** first-party modules only; before any credential is requested, `foundationctl pipeline sources` rejects remote modules, provisioners, `external` and `http` data sources, providers other than Google and foreign lock-file entries; Terraform may install only the Google provider from its registry; committed lock files; full commit SHAs.
- **Detective control:** dependency alerts; provider changes require security review.
- **Corrective action:** pin to a safe version, rotate access, inspect resources changed since adoption.
- **Residual risk:** medium. A signed official provider could still be compromised.

### T8 OPA policy bypass

- **Threat actor:** a developer avoiding a control, or an attacker.
- **Asset:** the governance baseline.
- **Attack vector:** skip the check, change the policy bundle, hide a violation as an unknown value, or alter the plan after checking.
- **Trust boundary:** inside 2.
- **Impact:** high.
- **Preventive control:** policies come from the pinned framework; unknown values fail mandatory rules; the digest ties the check to the plan; organization policies enforce independently.
- **Detective control:** compliance scans of live resources; the policy bundle version is recorded.
- **Corrective action:** block the run, fix the rule, and add a fixture that reproduces the bypass.
- **Residual risk:** medium. Some rules have no matching organization policy.

### T9 Manual console drift

- **Threat actor:** a customer administrator, usually well-intentioned.
- **Asset:** any managed resource.
- **Attack vector:** a direct change in the console or command line.
- **Trust boundary:** inside 3.
- **Impact:** medium to high.
- **Preventive control:** read-only human access by default; break-glass accounts for emergencies; organization policies.
- **Detective control:** drift and compliance scan twice a day, with an alert if it stops; alerts on human administrative changes.
- **Corrective action:** a reviewed change either adopts or reverses it.
- **Residual risk:** medium. Exposure can last until detection.

### T10 Destructive apply

- **Threat actor:** usually an operator by mistake; possibly an attacker.
- **Asset:** projects, networks, clusters, keys and data.
- **Attack vector:** a renamed key, a changed immutable setting or a wrong target causes replacement.
- **Trust boundary:** 2 to 3.
- **Impact:** critical.
- **Preventive control:** `prevent_destroy`, deletion protection, liens; policy blocks deleting critical types; deletions shown first in the review; no destroy workflow.
- **Detective control:** alerts on deletion of critical resources.
- **Corrective action:** use the provider's recovery window where one exists, restore from backup, reconcile.
- **Residual risk:** medium. Not every resource can be recovered.

### T11 Compromised runner

- **Threat actor:** attacker running code inside a job.
- **Asset:** the job's short-lived token and plan content.
- **Attack vector:** a malicious action or tool reads memory or the filesystem.
- **Trust boundary:** 2 to 3.
- **Impact:** high, within one customer and one stage.
- **Preventive control:** ephemeral hosted runners; minimal pinned tools; scanners kept out of credentialed jobs; separate plan and apply identities.
- **Detective control:** audit logs for unusual calls by deployment accounts.
- **Corrective action:** disable the account, wait for tokens to expire, review its activity.
- **Residual risk:** medium. A compromised apply job can act until its token expires.

### T12 Backup deletion

- **Threat actor:** ransomware operator or malicious insider.
- **Asset:** backups and previous state versions.
- **Attack vector:** delete backups before damaging the source.
- **Trust boundary:** inside 3.
- **Impact:** critical.
- **Preventive control:** deletion and restore withheld from deployers by role and deny rule; deployers denied disabling key versions; backup roles limited to tagged backup and cluster projects; cluster backups locked against deletion for 7 days by default, and retention locked for the BUSINESS and CRITICAL profiles; backup and restore destinations visible to drift detection; backups in a separate project and, if configured, another region.
- **Detective control:** alerts on deletion, on any change to a backup plan or channel, on a disabled or switched key version, on manual changes in the backup project, on failed backups and, for the two higher profiles, on silence.
- **Corrective action:** restore from soft delete or the second region, then rotate access.
- **Residual risk:** medium. An organization administrator may still remove unlocked backups, or disable the key that all of them need.

### T13 Audit log tampering

- **Threat actor:** privileged insider or attacker covering tracks.
- **Asset:** audit evidence.
- **Attack vector:** change a sink, add an exclusion, shorten retention or delete a bucket.
- **Trust boundary:** inside 3.
- **Impact:** high.
- **Preventive control:** dedicated project; retention locked by default; at least 365 days enforced by the module and the policy check; sink changes limited to the security deployer, and denied to the organization deployer; deployers are denied deleting sinks, buckets and logs.
- **Detective control:** alerts on sink, exclusion and retention changes, on changes to alerts, and when no audit log arrives for almost a day; OBS-01 repeated on a schedule.
- **Corrective action:** restore the sink; use Google's default admin activity logs to fill the gap.
- **Residual risk:** low to medium with locked retention, higher without it.

### T14 Supply-chain compromise

- **Threat actor:** attacker who compromises a tool, action or package.
- **Asset:** the pipeline of every customer that adopts the release.
- **Attack vector:** a moved tag or a malicious release. In March 2026 attackers redirected most `trivy-action` tags ([advisory](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23)).
- **Trust boundary:** 1 to 2.
- **Impact:** critical and multi-customer.
- **Preventive control:** SHA and checksum pinning; an approved action list; a waiting period before adopting new versions; two approvals and signed tags on the framework, compared daily; federation pinned to approved framework versions. Signed releases with provenance and ringed rollout are designed but not built.
- **Detective control:** bill of materials checked against advisories; comparison of released files with their source.
- **Corrective action:** stop the rollout, move customers to a safe release, treat reachable credentials as exposed.
- **Residual risk:** medium. A compromised framework release would affect many customers before detection. Rings limit how many.

## Mandatory isolation tests

Customer A's identity attempts each action against customer B. All must be denied, and each denial must appear in customer B's audit log where GCP records it.

| Attempt | Scenario |
|---|---|
| Read customer B's state | ISO-01 |
| Impersonate customer B's service accounts | ISO-02 |
| List or read customer B's projects | ISO-02, extended |
| Change customer B's infrastructure | ISO-02, extended |
| Retrieve customer B's backups | ISO-02, extended |

Each test also needs a positive control: the same call with customer B's own identity must succeed. Otherwise a typing error in the bucket name would look like proof of isolation.

**Status:** `PENDING EXTERNAL ACCESS`. Customer isolation has **not** been verified.
