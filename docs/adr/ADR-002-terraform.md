# ADR-002: Terraform as the IaC engine

**Status:** Proposed, awaiting review
**Date:** 23 December 2026

## Context
The platform needs reviewable plans, import support and wide GCP coverage.
## Problem
Which engine manages infrastructure?
## Alternatives
- **OpenTofu.** Similar language and an open-source licence; compatibility with newer Terraform features must be checked.
- **Pulumi.** General-purpose languages, but a smaller GCP reference base.
- **Config Connector.** Needs a running Kubernetes cluster to manage the foundation beneath it.
- **Terraform.** Required by the prompt, mature, widely known.
## Decision
Use Terraform, pinned to an exact version. Avoid features that would prevent a move to OpenTofu, unless an ADR accepts the cost.
## Consequences
Plans become the unit of review. Not everything has a Terraform resource; billing export setup is one example.
## Security implications
State and plans may contain sensitive values and need the controls in ADR-003.
## Operational implications
Terraform's Business Source License restricts some competing commercial uses. **Legal review is needed before commercial launch.** The installed 1.5.7 must be upgraded.
