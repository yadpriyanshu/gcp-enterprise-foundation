# org-policy

Stage 3. Sets the mandatory policies before any project exists. The `organization` account runs it.

[baselines/controls.yaml](../../baselines/controls.yaml) is the only list of controls. Customers cannot change it.

| Policy | Effect | Exception possible |
|---|---|---|
| `storage.publicAccessPrevention` | No public buckets | Yes |
| `storage.uniformBucketLevelAccess` | No access lists on single objects | No |
| `compute.skipDefaultNetworkCreation` | New projects have no default network | No |
| `compute.vmExternalIpAccess` | No external IPv4 addresses on VMs | Yes |
| `compute.disableVpcExternalIpv6` | No subnets with external IPv6 | Yes |
| `compute.requireOsLogin` | VM login uses IAM | Yes |
| `sql.restrictPublicIp` | No public IP addresses on Cloud SQL | Yes |
| `gcp.resourceLocations` | Only the customer's allowed regions | Yes |
| `iam.managed.disableServiceAccountKeyCreation` | No new service account keys | No |
| `iam.managed.disableServiceAccountKeyUpload` | No uploaded keys | No |
| `iam.automaticIamGrantsForDefaultServiceAccounts` | Default accounts do not receive Editor | No |
| `iam.allowedPolicyMemberDomains` | Only the customer's own directory and organization receive access | Yes |
| `iam.workloadIdentityPoolProviders` | Only GitHub can be added as an outside identity provider | Yes |

## Before the first deployment

Google already sets some of these policies on organizations created since 3 May 2024 ([source](https://docs.cloud.google.com/resource-manager/docs/secure-by-default-organizations)). A customer administrator lists them:

```bash
gcloud resource-manager org-policies list --organization=ORGANIZATION_ID
```

Copy the constraint names into `customer.yaml`. Policies in the baseline are then adopted and set to our values. Others are left alone.

```yaml
spec:
  organization:
    directory_customer_id: C01234567
    existing_policies:
      - constraints/iam.allowedPolicyMemberDomains
```

If one is missing from the list, the apply reports that it already exists and stops. Add it and run again.

**Existing organizations need care.** Adoption replaces the current values, including any other domains now allowed. The plan shows each change. Resources that already break a policy usually keep running, but creating or changing them can fail. Most of these policies have no dry-run mode ([source](https://docs.cloud.google.com/resource-manager/docs/organization-policy/dry-run-policy)), so check for conflicts first.

## Exceptions

Add an entry to `exceptions.yaml`, as described in [customer configuration](../../docs/architecture/06-customer-configuration.md#exceptions). It lifts the whole constraint for one project or folder. Removing the entry restores the baseline.

## How it is protected

The policy check compares each plan with the baseline without trusting this Terraform code. A policy that is missing, weaker, different or removed blocks the plan. So does any extra policy without an approved exception.

A policy set directly on a folder or project, outside this pipeline, can override the baseline there. The plan does not show it. The [scan](../../docs/runbooks/drift.md) looks for such policies twice a day.

**Publishes:** `enforced_constraints` and `exceptions`.

**Status:** tested through the full pipeline against a local imitation of Google's API. Not run against GCP.
