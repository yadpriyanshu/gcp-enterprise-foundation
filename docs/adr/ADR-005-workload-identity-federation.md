# ADR-005: WIF instead of static service account keys

**Status:** Proposed, awaiting review
**Date:** 23 December 2026

## Context
GitHub jobs need to act in customer organizations.
## Problem
How do they authenticate without long-lived secrets?
## Alternatives
- **Service account keys.** Easy to leak and hard to rotate across many customers.
- **Keys in a vault.** Still long-lived, and the vault becomes a shared target.
- **Workload Identity Federation.** Short-lived and conditional.
## Decision
Each customer has its own pool and provider, conditioned on numeric repository and owner IDs, branch, workflow and environment.
## Consequences
Federation must exist before any pipeline runs. Recreating a repository changes its ID and requires a federation update by the customer.
## Security implications
Google recommends numeric IDs because names can be reused ([source](https://docs.cloud.google.com/iam/docs/best-practices-for-using-workload-identity-federation)). A wrong condition is critical, so negative tests are mandatory.
## Operational implications
Customers can cut off the platform team at once by disabling the provider.
