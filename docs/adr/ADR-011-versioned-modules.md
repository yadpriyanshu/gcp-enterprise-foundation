# ADR-011: Versioned Terraform modules

**Status:** Proposed, awaiting review
**Date:** 23 December 2026

## Context
Many customers will run different versions at the same time.
## Problem
How are modules versioned and adopted?
## Alternatives
- **Follow the main branch.** Every merge affects every customer.
- **A version per module.** Flexible, but creates untested combinations.
- **One version for the whole framework.**
## Decision
Release the framework as one semantic version. Customers pin its commit SHA.
## Consequences
A small fix still creates a framework release. Support covers a stated number of versions; the proposal is the latest two minor versions.
## Security implications
Signed releases and SHA pins prevent silent changes. Urgent fixes need a fast path that still includes a reviewed plan.
## Operational implications
Upgrades arrive as generated pull requests in rings.
