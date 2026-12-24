# ADR-003: GCS remote Terraform state

**Status:** Proposed, awaiting review
**Date:** 23 December 2026

## Context
State is sensitive, must be shared by pipelines, and must survive mistakes.
## Problem
Where is state stored, and who owns it?
## Alternatives
- **HCP Terraform.** Strong workflow, but places all customers' state with another shared provider.
- **One platform bucket.** Simple, and breaks isolation.
- **Customer-owned GCS buckets.** Isolated, with native locking.
## Decision
Each customer owns separate buckets for bootstrap state, foundation state, plans, records and interface files.
## Consequences
Bootstrap must create the storage before remote state can be used, so its state is migrated once.
## Security implications
Customers control and can audit access. Pipelines cannot reach bootstrap state. Per-prefix access must be proven in M1.
## Operational implications
Versioning and soft delete support recovery. Platform staff cannot casually inspect state, which makes support slower by design.
