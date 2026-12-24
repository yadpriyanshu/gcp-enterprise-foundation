# Modules and interface contracts

**Status:** `state-backend`, `workload-identity-federation`, `service-accounts`, `organization-hierarchy`, `organization-policies`, `project-factory`, `iam-bindings`, `security/kms`, `security/scc`, `security/secret-manager`, `security/supply-chain`, `observability/log-sinks`, `observability/alerting`, `observability/dashboards`, and the `vpc`, `shared-vpc`, `nat`, `firewall` and `dns` networking modules are implemented. The rest are proposed contracts. Argument names must be checked against the pinned provider schema before coding.

## Rules

Every module has the files required by section 6 of the prompt, typed and described variables, validation, tests and at least one example. Modules do not configure providers or backends, do not read remote state, and do not embed project IDs or regions. Collections use `for_each` with stable keys, so removing one entry never re-creates another.

Every module whose resources support labels accepts `labels`. Critical resources are always protected from deletion. There is no input to turn that off.

## Module list

The prompt lists 46 modules. This design starts with 31.

| Area | Modules |
|---|---|
| Bootstrap (2) | `state-backend`, `workload-identity-federation` |
| Organization (3) | `organization-hierarchy`, `organization-policies`, `project-factory` |
| IAM (2) | `iam-bindings`, `service-accounts` |
| Networking (7) | `networking/vpc`, `networking/shared-vpc`, `networking/nat`, `networking/firewall`, `networking/dns`, `networking/psc`, `networking/vpn` |
| Security (6) | `security/kms`, `security/secret-manager`, `security/scc`, `security/cloud-armor`, `security/vpc-sc`, `security/supply-chain` |
| GKE (3) | `gke/cluster`, `gke/node-pool`, `gke/fleet` |
| Observability (3) | `observability/log-sinks`, `observability/alerting`, `observability/dashboards` |
| FinOps (2) | `finops/budgets`, `finops/billing-export` |
| Backup (3) | `backup-dr/gke`; `backup-dr/cloud-sql` and `backup-dr/cloud-storage` are not written, because this framework creates no database or application bucket |

### What was merged, moved or deferred

| Prompt module | Outcome | Reason |
|---|---|---|
| `organization`, `folders` | `organization-hierarchy` | The organization is an input, not a resource |
| `billing` | `project-factory` | A billing link belongs to its project |
| `organization-policies` (listed twice) | One module | Two owners of one policy would conflict |
| `networking/subnets` | `networking/vpc` | Subnets share the network's lifecycle |
| `networking/ipam` | Configuration validation | Overlap must be caught before Terraform runs |
| `networking/router` | `networking/nat`, `networking/vpn` | A router is an implementation detail of each |
| `networking/ncc` | Deferred | Only the hub-and-spoke profile may need it |
| `security/audit-logs`, `observability/logging` | `observability/log-sinks` | Same resources, different settings |
| `security/binary-authorization`, `gke/binary-authorization` | `security/supply-chain` | One policy per project, needing one owner |
| `gke/workload-identity`, `gke/network-policy` | `gke/cluster` | Cluster settings, not separate resources |
| `gke/monitoring` | `gke/cluster` and `observability/alerting` | Collection is a cluster setting; alerts are shared |
| `gke/backup` | `backup-dr/gke` | Listed twice under different names |
| `observability/monitoring`, `observability/log-metrics` | `observability/alerting` | Metrics exist to support alerts |
| `finops/cost-allocation` | Labels plus queries in the `finops` root | A view would need a pipeline that can read cost data |
| `backup-dr/recovery` | Runbooks and scripts | Recovery is a procedure |

## Contracts

Main inputs and outputs only. Types are abbreviated.

### Bootstrap, organization and IAM

| Module | Key inputs | Key outputs | Guards |
|---|---|---|---|
| `state-backend` | `project_id`, `location`, `roots` map of plan and apply members, optional `kms_key_id` | Bucket names | Public access and unversioned buckets cannot be selected |
| `workload-identity-federation` | `project_id`, `project_number`, `github_owner_id`, `github_repository_id`, `framework_repository`, `workflows`, `framework_refs`, `environments` | Provider name, principal identifiers | IDs must be numeric; the condition cannot be empty |
| `organization-hierarchy` | `organization_id`, `folders` map | `folder_ids` map | Protected folders; two levels at most; unique names |
| `organization-policies` | `organization_id`, `policies` map, `exceptions` map | Enforced constraints, exceptions | Policies protected from deletion; exceptions cannot cover the organization |
| `project-factory` | `billing_account_id`, `projects` map (`project_id`, `name`, `folder_id`, `apis`, `labels`, `critical`) | `project_ids`, `project_numbers` | Protected from deletion; no default network; liens on critical projects |
| `iam-bindings` | `grants` map (`scope`, `role`, `member`) | Scope of each grant | Rejects single people, public members, basic roles and organization scope |
| `service-accounts` | `project_id`, `accounts` map with their `impersonators` | Emails | Has no key resource at all |

`iam-bindings` adds individual members and does not take over a whole policy, so it cannot erase access that Google or the customer manages. Access added outside Terraform is found by compliance scans instead.

### Networking

| Module | Key inputs | Key outputs | Guards |
|---|---|---|---|
| `networking/vpc` | `project_id`, `name`, `subnets` map with ranges and secondary ranges, `flow_log_sampling`, `google_api_ranges`, `internet_route` | `network_id`, `subnets` with range names | No automatic subnets or internet route; private access and flow logs on |
| `networking/shared-vpc` | `host_project_id`, `subnet_regions`, `service_projects` | Attached project IDs | Access granted per subnet, not per host project |
| `networking/nat` | `project_id`, `network_id`, `regions` | Regions | Errors logged |
| `networking/firewall` | `project_id`, `network_id`, `internal_ranges`, `google_api_ranges`, `internet_https`, `rules` map | Policy ID | Denies and logs by default; rejects sources wider than /8; every rule needs a description |
| `networking/dns` | `project_id`, `network_id`, `google_api_domains`, `google_api_addresses` | Zone names | Private only; lookups logged |
| `networking/psc` | `network_id`, `endpoints` | Endpoint addresses | Off by default |
| `networking/vpn` | `network_id`, `peers`, secret references | Tunnel names | Off by default; shared keys come from Secret Manager |

### Security

| Module | Key inputs | Key outputs | Guards |
|---|---|---|---|
| `security/kms` | `project_id`, `name`, `location`, `keys` set, `users` map, `labels` | `key_ids` | Rotation required; destruction prevented. Only Google service accounts can be given the use of a key |
| `security/secret-manager` | `project_id`, `location`, `secrets` map with `readers`, `value_managers` | Secret IDs | Never accepts secret values; managers cannot read them |
| `security/scc` | `organization_id`, `project_id`, `name`, `regions` | Topic and notification IDs | Fails if Security Command Center is not active |
| `security/cloud-armor` | `policies` map | Policy IDs | Off unless a public load balancer exists |
| `security/vpc-sc` | `perimeters`, `ingress`, `egress`, `dry_run` | Perimeter names | Off by default; dry-run first |
| `security/supply-chain` | `project_id`, `location`, `repositories` map with `readers` and `writers`, `vulnerability_scanning`, `cluster_projects`, `allowed_images` | Repository addresses, protected cluster projects | Tags cannot be moved. Clusters run only images from listed sources. Signing is not built |

### Workloads and operations

| Module | Key inputs | Key outputs | Guards |
|---|---|---|---|
| `gke/cluster` | `project_id`, `name`, `network_id`, `subnet_id`, `location`, `secrets_key_id`, `node_service_account`, `release_channel`, `admin_access`, `maintenance_window` | `cluster_id`, workload pool | Private nodes, workload identities, encrypted secrets and image rules are fixed on; always regional; no version is hardcoded |
| `gke/node-pool` | `project_id`, `location`, `cluster_name`, `name`, `machine_type`, `min_nodes`, `max_nodes`, `service_account` | Pool name | Secure Boot; rejects the default service account |
| `gke/fleet` | `cluster_id` | Membership ID | Not built. Nothing here needs a fleet yet |
| `observability/log-sinks` | `organization_id`, `project_id`, `location`, `name`, `filter`, `retention_days`, `locked`, `writer_identity` | Bucket and sink IDs | Fails if Google uses another writer; the `iam` root grants its access |
| `observability/alerting` | `project_id`, `monitored_projects`, `log_bucket`, `emails`, `log_alerts`, `metric_alerts` | Alert IDs, log metric names | Every alert needs a recipient and must say what to do. The text is in the email, because customers may not be able to open a link into this repository |
| `observability/dashboards` | `project_id`, `dashboards` map | Dashboard IDs | None |
| `finops/budgets` | `billing_account_id`, `organization_id`, `project_id`, `name`, `amount`, `currency`, `thresholds`, `emails` | Budget ID | Needs a threshold; always tells the billing administrators; protected from deletion |
| `finops/billing-export` | `project_id`, `location` | Dataset ID and location | Creates the dataset only; data never expires; leaves access to Google |
| `backup-dr/gke` | `cluster_id`, `project_id`, `location`, `key_id`, `target_rpo_minutes`, `retention_days`, `delete_lock_days` | Backup plan ID | Separate project; young backups cannot be deleted |
| `backup-dr/cloud-sql` | `profile` | Backup settings for instance owners | Supplies settings, creates no database |
| `backup-dr/cloud-storage` | `bucket`, `versioning`, `retention` | None | Locking retention needs explicit confirmation, as it cannot be undone |

## Interfaces between roots

| Producer | Published fields | Consumers |
|---|---|---|
| `hierarchy` | Folder IDs | `org-policy`, `projects`, `iam` |
| `projects` | Project IDs and numbers | All later roots |
| `iam` | Functions that have access | None yet; it shows that the stage has run |
| `audit-kms` | Audit bucket and sink IDs, key IDs | `networking`, `security`, `monitoring`, `gke`, `backup` |
| `networking/*` | Host project, network and subnet IDs, secondary range names, attached projects | `gke` |
| `security` | Findings topic, secret names, image repository addresses, projects whose clusters have image rules | `monitoring`, `gke` |
| `gke/*` | Cluster IDs | `monitoring`, `backup` |

`monitoring` does not read cluster IDs yet, and there are no cluster alerts. When they are built, it will read cluster IDs only if they exist, and run again after a cluster is added. That is an update, not a cycle in the first deployment.

**Compatibility:** adding a field is a minor schema change. Renaming, removing or changing the meaning of a field is a major change and needs both versions published for one release.
