# ADR-010: Customer-owned observability

**Status:** Proposed, awaiting review
**Date:** 23 December 2026

## Context
Logs can contain personal and security-sensitive data.
## Problem
Where do logs and metrics live?
## Alternatives
- **Central platform logging.** Convenient, and creates a shared store of all customers' data.
- **Customer-owned, with no reporting.** Isolated, but the platform team cannot see platform health.
- **Customer-owned, with sanitized status.**
## Decision
Logs and metrics stay in the customer's organization. The platform team receives counts and status.
## Consequences
Support staff need approved, temporary access to investigate.
## Security implications
A breach of the platform does not directly expose customer logs. Counts can still be sensitive and are access-controlled.
## Operational implications
The customer pays for its log volume, so retention and exclusions are part of onboarding.
