# Customer configuration

**Status:** steps 1 to 3 of validation are implemented and unit tested. Step 4 and the merging of layers are not.

## Four separate layers

| Layer | Location | Who changes it |
|---|---|---|
| Platform defaults | Framework repository | Platform team, by release |
| Customer configuration | Customer repository | Customer team or platform team |
| Approved exceptions | Customer repository, separate protected file | Security reviewers |
| Mandatory baseline | Framework repository | Platform security, by release |

They are combined in that order, and later layers win. The baseline is applied last and can be altered only by a valid exception to a control marked as exceptable. The combined result is hashed and stored with each deployment record.

## Example

This is the prompt's example with its indentation restored and its unsafe fields removed.

```yaml
apiVersion: gcp-enterprise-foundation/v1
kind: CustomerFoundation
metadata:
  customer_id: customer-a
  customer_name: Customer A
  framework_version: "0.1.0"
spec:
  organization:
    organization_id: "123456789012"
    directory_customer_id: C01234567
    billing_account_id: "AAAAAA-BBBBBB-CCCCCC"
  regions:
    primary: asia-south1
    allowed: [asia-south1, asia-south2]
  projects:
    id_suffix: x1
    cost_center: platform
    owner: platform-team
  network:
    profile: shared_vpc
    environments:
      prod:
        cidrs: ["10.0.0.0/16"]
        subnets:
          app: { range: 10.0.0.0/20 }
          gke:
            range: 10.0.16.0/20
            secondary_ranges: { pods: 10.0.128.0/17, services: 10.0.32.0/20 }
      nonprod:
        cidrs: ["10.1.0.0/16"]
        subnets:
          app: { range: 10.1.0.0/20 }
          gke:
            range: 10.1.16.0/20
            secondary_ranges: { pods: 10.1.128.0/17, services: 10.1.32.0/20 }
    connected_external_cidrs: []
    nat_enabled: true
  security:
    vpc_service_controls: false
    scc_tier: standard
  monitoring:
    alert_emails: [cloud-alerts@example.com]
  gke:
    enabled: true
    location: asia-south1
    release_channel: REGULAR
    environments: [prod]
    node_pools:
      general: { machine_type: e2-standard-4, min_nodes: 3, max_nodes: 9 }
  finops:
    budget_amount: 3000
    currency: INR
    alert_thresholds: [0.5, 0.8, 1.0]
  backup:
    profile: STANDARD
    cross_region: true
    location: asia-south2
    retention_days: 30
  approvals:
    customer_approver_required: false
```

`directory_customer_id` is the customer's Google Workspace or Cloud Identity ID. Only identities from that directory and organization can receive access. `existing_policies` is optional and lists policies to adopt, as described in the [org-policy root](../../roots/org-policy/README.md).

`spec.hierarchy` is optional. It renames the five mandatory folders or adds others, as described in the [hierarchy root](../../roots/hierarchy/README.md). It cannot remove one.

`spec.projects` sets the project ID suffix and default labels, and can add projects, as described in the [projects root](../../roots/projects/README.md). The billing account always belongs to the customer.

`spec.access.groups` is optional and names the customer's own groups, as described in the [iam root](../../roots/iam/README.md).

`spec.access.organization_admins` is optional and lists people, groups or service accounts that may keep powerful access of their own. **It grants nothing.** The [scan](../runbooks/drift.md) reports everyone else who has such access.

`spec.network` sets the ranges, subnets and extra firewall rules of each environment, as described in the [networking roots](../../roots/networking/README.md). Subnets are permanent. A project uses them through `spec.projects.additional.<key>.subnets`.

`spec.security` lists secrets, container image repositories and who may use them, as described in the [security root](../../roots/security/README.md). It never holds a secret value. `vpc_service_controls: true` is rejected until it is built.

`spec.monitoring.alert_emails` is required and says who receives alerts. `spec.access.break_glass_accounts` is optional and lists emergency accounts to watch. Both are described in the [monitoring root](../../roots/monitoring/README.md).

`spec.finops` sets the monthly budget, and optionally extra addresses and the region for cost data, as described in the [finops root](../../roots/finops/README.md).

`spec.gke` is optional. It sets which clusters are built, their size, their upgrades and which images they may run, as described in the [gke roots](../../roots/gke/README.md).

`spec.backup` sets how much work may be lost, where backups are kept and for how long, as described in the [backup root](../../roots/backup/README.md). The place is permanent.

`spec.audit_logs` is optional. It sets how long audit logs are kept and whether that is locked for good, as described in the [audit-kms root](../../roots/audit-kms/README.md).

### Fields removed from the prompt's example

| Field | Reason |
|---|---|
| `wif_enabled`, `service_account_keys` | Federation is the only supported method |
| `organization_policies`, `cloud_kms`, `security_command_center` | Mandatory |
| `private_google_access`, `private_nodes`, `workload_identity` | Mandatory |
| `centralized_logging`, `centralized_monitoring`, `billing_export` | Mandatory |

A field that must always be `true` misleads readers and invites someone to try `false`. Unknown fields are rejected, so an old file containing them fails with an explanation.

## Validation

| Step | Needs GCP | Checks |
|---|---|---|
| 1. Schema | No | Required fields, types, allowed values, name formats, no unknown fields |
| 2. Meaning | No | CIDR validity and overlap, subnets inside their environment, firewall rules, projects matched to the right network, clusters that fit their subnet, regions within the allowed list, valid stage combinations, framework compatibility. Registration refuses a customer ID that is already in use |
| 3. Safety | No | Mandatory baseline intact, exceptions valid and unexpired, no text resembling a credential |
| 4. Live | Yes, read-only | Organization reachable, billing account open, **currency matches**, required access present, quotas |

The Budgets API requires the currency to match the billing account ([source](https://docs.cloud.google.com/billing/docs/reference/budget/rest/v1/billingAccounts.budgets)). The example uses INR only to illustrate this.

JSON Schema is the published contract. Pydantic models implement steps 2 and 3, and a test keeps the two in agreement.

## Exceptions

```yaml
exceptions:
  - id: EXC-0001
    control: storage.publicAccessPrevention
    scope: projects/example-public-site
    justification: Public website assets
    owner: customer-web-team
    approved_by: security-reviewer
    approval_reference: PR-42
    approved_on: "2027-01-10"
    expires_on: "2027-04-10"
```

- Scope must name specific resources. Organization-wide exceptions are rejected.
- An exception to an organization policy lifts the whole constraint for that scope.
- Only one exception may cover the same control and scope.
- The proposed maximum duration is 90 days. Warnings start 14 days before expiry.
- Expiry blocks new deployments to that scope and opens an incident. It does not change running infrastructure automatically.
- These controls can never be excepted: service account keys for CI/CD, public access to state, audit log routing, and federation identity conditions.

## Required labels

`customer_id`, `environment`, `application`, `cost_center` and `owner` are labels. `project_id`, `region` and `service` come from billing data and are not repeated. Label values allow a limited character set, so `owner` holds a team identifier, not an email address.
