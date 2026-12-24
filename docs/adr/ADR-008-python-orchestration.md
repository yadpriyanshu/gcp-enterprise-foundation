# ADR-008: Python orchestration

**Status:** Proposed, awaiting review
**Date:** 23 December 2026

## Context
Something must validate configuration, order stages and report status.
## Problem
How much orchestration is needed, and where does it run?
## Alternatives
- **Shell scripts and workflow files only.** Hard to test.
- **Terragrunt or Terraform Stacks.** Help with ordering, but not customer lifecycle or approvals.
- **A hosted service with a database.** Unjustified at this scale, and a shared target.
- **A stateless Python CLI.**
## Decision
Build `foundationctl` as a CLI that runs locally and in workflows. It never creates GCP resources.
## Consequences
Metadata lives in Git and customer buckets. Queries across customers are basic.
## Security implications
The CLI holds no cloud credentials. It uses the operator's own GitHub access.
## Operational implications
No server to run. Revisit if registry conflicts or slow status queries become common.
