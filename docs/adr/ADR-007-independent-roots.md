# ADR-007: Independent Terraform deployment roots

**Status:** Proposed, awaiting review
**Date:** 23 December 2026

## Context
A foundation covers many resource types with different owners and risk.
## Problem
How should state be divided?
## Alternatives
- **One root.** Simple references, very large blast radius, broad permissions.
- **A root per module.** Too many dependencies and approvals.
- **A root per stage, split by environment where risk differs.**
## Decision
Use the third option. Production and non-production networks are separate roots, as is each cluster.
## Consequences
Values cross roots through published interface files (ADR-015), and a resolver orders the stages.
## Security implications
Each root has its own identities, limiting what one compromised job can do.
## Operational implications
More approvals during onboarding, and smaller plans that people can actually review.
