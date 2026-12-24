# ADR-012: Reconciliation instead of destructive rollback

**Status:** Proposed, awaiting review
**Date:** 23 December 2026

## Context
Terraform applies are not atomic and can stop part way.
## Problem
What happens after a failed apply?
## Alternatives
- **Destroy and start again.** Risks data and working infrastructure.
- **Automatically apply the previous version.** It may delete or replace resources.
- **Plan again from the current state.**
## Decision
Keep what succeeded, record the failure, and continue through a new reviewed plan. Reverting configuration is an ordinary reviewed change.
## Consequences
An environment can stay partly deployed for a while, and its status must say so.
## Security implications
Partial states can lack later controls. Stage order places policy, audit logging and IAM first to limit this.
## Operational implications
Operators need a runbook for partial failures. DR-02 must prove the process.
