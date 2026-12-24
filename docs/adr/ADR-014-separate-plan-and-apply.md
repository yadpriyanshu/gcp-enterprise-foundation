# ADR-014: Separate plan and apply identities

**Status:** Proposed, awaiting review
**Date:** 23 December 2026

## Context
Planning happens before approval and runs often. Applying is rare and powerful.
## Problem
Should both use the same account?
## Alternatives
- **One account.** Fewer identities, but write access exists before approval.
- **Two accounts per function.**
## Decision
Use a read-only plan account and a separate apply account for each function. Only the protected environment can use the apply account.
## Consequences
19 accounts per customer, after organization policies got a deployer of their own. Plans run without a state lock, and Terraform rejects a plan whose state has changed.
## Security implications
Compromising a plan job cannot change infrastructure, but it can read state, so it still matters.
## Operational implications
Account names must stay out of Terraform configuration, or a saved plan may carry the wrong identity into apply. M1 tests this.
