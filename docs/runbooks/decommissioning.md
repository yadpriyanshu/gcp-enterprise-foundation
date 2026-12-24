# Remove a protected resource, or decommission a customer

> **Never rehearsed.** Removing protected resources is the most dangerous change this framework allows. Rehearse in a test organization.

**Who:** the customer asks; platform security reviewers approve. Removing a whole customer also needs a customer administrator.

Protected resources, such as projects, folders, keys, log buckets, deny policies, firewall policies, NAT gateways and backup plans, are never deleted by an ordinary change. Two things stop it:

- the policy check blocks any plan that deletes or replaces one (`CRITICAL-DELETE`);
- many also carry `prevent_destroy` in Terraform, or deletion protection in Google Cloud.

## Remove one resource

1. Confirm that nothing depends on it, and that the data in it is either copied or no longer needed. A deleted key makes everything it encrypted unreadable, forever.
2. Add an exception to `exceptions.yaml` in a pull request:

```yaml
- id: EXC-0042
  control: foundation.destructiveChange
  scope: projects/CUSTOMER-netp-SUFFIX
  justification: The customer no longer allows internet access from production.
  owner: network-team
  approved_by: security-reviewer
  approval_reference: CHG-1234
  approved_on: "2027-01-10"
  expires_on: "2027-01-17"
  addresses:
    - module.network.module.nat.google_compute_router_nat.this["asia-south1"]
```

   `addresses` must name each resource exactly as the plan shows it. The exception allows nothing else, and stops working when it expires. Keep it to days.
3. Make the change in `customer.yaml` in the same pull request.
4. If the resource carries `prevent_destroy`, the plan fails in Terraform before the policy check. That needs a framework change, which the platform team reviews separately. Do not edit the framework in a customer repository.
5. After the apply, remove the exception.

## Decommission a customer

The pipeline cannot do this. Pipelines are denied deleting projects and folders, removing liens and changing deny policies.

1. Agree in writing what data must be kept, for how long and where. Locked log buckets and locked backups cannot be deleted before their retention ends, by anyone.
2. Export what must be kept.
3. Disable the `github` provider in the `github` workload identity pool. This ends all pipeline access at once.
4. Archive the customer repository, and set the registry entry to `DECOMMISSIONED`.
5. A customer administrator then removes liens, and deletes projects and folders, in this order: workload projects, cluster and network projects, then the security projects, and the bootstrap folder last. Projects stay recoverable for 30 days.
6. Remove the deny policies and custom roles that bootstrap created, then the `foundation-role` tag.

## Afterwards

- [ ] No exception for `foundation.destructiveChange` is still in force.
- [ ] For a decommissioned customer: the scan schedule is gone and no alert channel still points at the platform team.
