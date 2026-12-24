# IAM permission matrix

**Status:** the bootstrap grants and the [iam root](../../roots/iam/README.md) are written and unit tested, but untested in a real organization. The roles are a starting point from design knowledge. Each needs checking against current documentation, then reducing by testing in a real organization. Rows are **TV** (to verify) unless marked **Documented**.

## Identities

Nine deployment functions, each with a plan and an apply account, plus one verifier: 19 accounts per customer. Each plan account has its own GitHub environment, `plan-<function>`, and the verifier and the scan report use `scan`.

| Function | Stages | Apply environment |
|---|---|---|
| `organization` | 2, 4 | `apply-organization` |
| `orgpolicy` | 3 | `apply-orgpolicy` |
| `iam` | 5 | `apply-iam` |
| `security` | 6, 8 | `apply-security` |
| `networking` | 7 | `apply-networking` |
| `observability` | 9 | `apply-observability` |
| `finops` | 10 | `apply-finops` |
| `gke` | 11 | `apply-gke` |
| `backup` | 12 | `apply-backup` |
| `verifier` | 13, 14 | none, read-only |

Bootstrap gives access to `organization` and `iam` only. The `iam` stage grants access on folders and projects, so later deployers have no power before stage 5. It cannot grant access on the organization itself, so organization-wide rows for later stages must be added to bootstrap with those stages. Access to state prefixes is set at bootstrap for all.

## Apply accounts

| Function | Scope | Candidate roles | Limits |
|---|---|---|---|
| `organization` | Organization | Folder Creator, Folder Editor, Project Creator, Tag Viewer, Tag User on the `foundation-role` key, and a custom role to maintain projects and bind tags | Not Folder Admin, which could change IAM on any folder. Denied on the bootstrap folder, and denied the work of every other function |
| `orgpolicy` | Organization | Organization Policy Administrator | Nothing else. Split from `organization` so that a compromised project deployer cannot lift guardrails |
| `organization` | Billing account | Billing Account User | Granted by the customer |
| `iam` | Organization | Folder IAM Admin, Project IAM Admin, and a custom role to read the organization's logging settings | Conditions allow only listed roles, at most 10 in each of nine lists: folders, read-only roles on any project, and one list each for the key, log, security, cost, cluster, network and backup projects, which applies only where the project's `foundation-role` tag matches; denied on bootstrap |
| `security` | Organization | Custom role to create and change log sinks | Sink deletion denied. GCP does not limit where a sink may send logs; the policy check does |
| `security` | Organization | Custom role to create and change findings notifications | Deletion left out. It cannot change other Security Command Center settings |
| `security` | Key management and audit logging projects | Cloud KMS Admin; Logs Configuration Writer | Using or destroying keys, and deleting logs, denied |
| `security` | Security operations project | Secret Manager Admin, Artifact Registry Administrator, Pub/Sub Admin | Reading, adding or destroying secret values, pushing or deleting images, and deleting secrets, repositories or topics denied |
| `networking` | Networking folder | Compute Network Admin, Compute Security Admin, Shared VPC Admin, DNS Administrator | Can attach projects in the Production and Non-production folders to a shared network, and nothing else there |
| `observability` | Audit logging project | Monitoring Editor | Deleting alerts denied |
| `observability` | Organization | Custom role to count log entries and add projects to the metrics scope | Google's role for log metrics could also shorten audit log retention. Google asks for access in every project that is added |
| `finops` | Billing account | Custom role to create and change budgets | Granted by the customer. No payment access, and no deletion. If the account is outside the organization, Google's Costs Manager role is needed, which can also redirect the export |
| `finops` | Cost reporting project | BigQuery User, Monitoring NotificationChannel Editor | Creating a dataset makes the account its owner, so reading, changing, exporting or deleting data, and changing access, are denied |
| `gke` | Each cluster project | Kubernetes Engine Cluster Admin, Compute Viewer, Service Account User | Cannot read or change what is inside a cluster. Deleting a cluster is denied. The last role covers the project, where only the node account is meant to exist |
| `security` | Each cluster project | Binary Authorization Policy Editor | The `gke` account cannot change which images may run |
| `backup` | Organization | Custom role to create and change backup plans and channels | Only on projects tagged `backup` or `cluster`. No deletion and no restore, which are also denied |

The IAM deployer is the most sensitive item in the matrix. Its condition and the deny policy on the bootstrap folder must both be proven by failing requests in a real organization.

**Creator access (TV):** Google documents that creating a folder grants Folder Admin on it ([source](https://docs.cloud.google.com/resource-manager/docs/access-control-folders)), and project creators receive similar access. The `organization` account would therefore gain exactly the power it was denied. Bootstrap adds an organization-level deny policy: this account cannot change access to, move or delete any folder or project, whatever roles it holds. Owner also gives access to what is inside a project. Pipelines cannot remove that grant, because the IAM deployer may only touch approved roles. A customer administrator removes it, as the [projects root](../../roots/projects/README.md) describes. A custom role covers what the account still needs.

**Deny rules for every deployment account.** Google's role reference shows that [Secret Manager Admin](https://docs.cloud.google.com/iam/docs/roles-permissions/secretmanager) can read secret values, and that [Cloud KMS Admin](https://docs.cloud.google.com/iam/docs/roles-permissions/cloudkms) can change access on keys, so its holder could allow itself to decrypt. Bootstrap therefore denies all 19 accounts reading or changing secret values, pushing or deleting images, using or destroying keys, deleting or restoring cluster backups, creating service account keys, reading, changing or deleting BigQuery data, and deleting logs, sinks, alerts or clusters. All except `tf-apply-gke` are also denied using other service accounts. Without that rule, a stolen IAM deployer could give itself Service Account User in any project outside bootstrap.

A real organization must confirm that these requests fail and that creation still works.

## Plan accounts and verifier

Read-only equivalents of the matching apply account, plus permission to read IAM policies where Terraform refreshes them. They cannot change infrastructure or read secret values. They can write only to their own prefix in the plans bucket.

The verifier can search Cloud Asset Inventory across the organization through a custom role with four permissions. The role also lets it read metrics in the whole organization, which hold measurements and labels but no content. It can read interfaces and records, and add scan and verification records. It cannot read state or plans, or change or delete a record. **Documented:** both searches and the permission to use the API ([source](https://docs.cloud.google.com/asset-inventory/docs/access-control)).

## Service agents

| Agent | Needs | Status |
|---|---|---|
| Cloud Storage service agent | Encrypt and decrypt on the state key, if customer-managed keys are used | **Documented** ([source](https://developer.hashicorp.com/terraform/language/backend/gcs)) |
| GKE service agent, Google APIs service agent | Compute Network User on the `gke` subnet. The GKE agent also needs Host Service Agent User on the network project, and use of the `gke` key | **Documented** ([source](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/cluster-shared-vpc)) and built. When Google creates the agent is TV |
| Cluster nodes, `gke-nodes` in each cluster project | Default Node Service Account role in that project, and pulling images | **Documented** ([source](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/service-accounts)) and built |
| Log sink writer identity, `service-org-<organization ID>@gcp-sa-logging.iam.gserviceaccount.com` | Logs Writer and Logs Bucket Writer on the audit logging project | **Documented** ([source](https://docs.cloud.google.com/logging/docs/export/aggregated_sinks)). Whether it exists before the first sink is TV |
| Security findings notification account, `service-org-<organization ID>@gcp-sa-scc-notification.iam.gserviceaccount.com` | Publishing to the findings topic | **Documented** as granted by Google when the notification is created ([source](https://docs.cloud.google.com/security-command-center/docs/how-to-notifications)). Whether domain restriction allows it is TV |
| Backup for GKE service agent of the backup project | Its own service agent role in the backup project and each cluster project, and use of the `backup` key | **Documented** ([source](https://docs.cloud.google.com/kubernetes-engine/docs/add-on/backup-for-gke/how-to/cross-project-backups)) and built. Whether domain restriction allows it is TV |
| GKE service agent of each cluster project | Cross-project service agent role in the backup project, and use of the `backup` key | **Documented** (same source) and built |

## People

The customer names its groups in `customer.yaml`, and the [iam root](../../roots/iam/README.md) gives them access. Organization administrators and billing viewers are managed by the customer.

| Group | Access | Standing |
|---|---|---|
| `gcp-org-admins` | Organization Administrator | Break-glass only |
| `gcp-security-admins` | Security findings and policy review | Read; elevation by request |
| `gcp-network-admins` | Network viewing and troubleshooting | Read; elevation by request |
| `gcp-platform-engineers` | Non-production project access | Limited |
| `gcp-observability-admins` | Dashboards and alerts. Members can also switch alerts off, which raises an alert | Yes |
| `gcp-auditors` | Audit logs and configuration, read-only | Yes |
| `gcp-cost-viewers` | Cost data in BigQuery, read-only | Yes |
| `gcp-billing-viewers` | Costs, read-only | Yes |
| Customer billing administrator | Console setup of billing export | Billing Account Costs Manager or Administrator, plus BigQuery User on the dataset project, for usage cost export. **Documented** ([source](https://docs.cloud.google.com/billing/docs/how-to/export-data-bigquery-setup)) |

New GCP organizations grant Project Creator and Billing Account Creator to everyone in the domain ([source](https://docs.cloud.google.com/resource-manager/docs/creating-managing-organization)). Onboarding removes both grants after confirming that nobody relies on them.

## Federation conditions

The provider accepts a token only if **all** of these match:

| Claim | Must equal |
|---|---|
| `repository_owner_id` | The platform GitHub organization's numeric ID |
| `repository_id` | This customer's repository ID |
| `ref` | The default branch |
| `job_workflow_ref` | Starts with the approved reusable workflow prefix in the framework repository |
| `environment` | `plan`, or the matching `apply-*` environment |
| `runner_environment` | GitHub-hosted |

Each apply account may be used only by tokens from its own environment.

**Open question for M1:** `job_workflow_ref` includes the framework version. Matching the exact version is safest but requires a federation change at every upgrade, and no pipeline may change federation. Matching only the path is practical. The proposal is to match the path and enforce the version through repository rules. Customers wanting the strict form can choose it.

## Enforcement

- Basic roles, public members and service account keys are blocked by OPA. Organization policies back this up where a constraint exists.
- Groups are created in Cloud Identity by the customer or their identity provider sync. Terraform refers to them and checks that they exist.
- Any new permission needs a documented reason and a negative test showing what the account still cannot do.
