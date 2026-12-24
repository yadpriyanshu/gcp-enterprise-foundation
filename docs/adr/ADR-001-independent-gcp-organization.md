# ADR-001: Independent GCP organization per customer

**Status:** Proposed, awaiting review
**Date:** 23 December 2026

## Context
The platform team will manage foundations for many unrelated customers.
## Problem
What is the isolation boundary between customers?
## Alternatives
- **Folder per customer in one organization.** Cheap and simple, but organization administrators and policies are shared.
- **Project per customer.** Weaker still.
- **Organization per customer.** Strongest boundary, more setup.
## Decision
Each customer uses its own GCP organization, owned by that customer.
## Consequences
Customers must have a Cloud Identity or Workspace domain before onboarding. The platform validates an organization and does not create one. Cross-customer reporting needs a separate path.
## Security implications
No shared GCP administrator exists, and a mistake in one organization cannot spread to another through IAM inheritance. GitHub remains shared; see ADR-013.
## Operational implications
Quotas, policies and support are handled per customer. Customers can leave by removing the platform team's access.
