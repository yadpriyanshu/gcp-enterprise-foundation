# ADR-006: OPA and Organization Policies

**Status:** Proposed, awaiting review
**Date:** 23 December 2026

## Context
Governance must cover both pipeline changes and direct changes.
## Problem
Where are controls enforced?
## Alternatives
- **OPA only.** Misses console and API changes.
- **Organization policies only.** Late feedback, and cannot express every rule.
- **Both, plus live compliance scans.**
## Decision
Use all three. Mandatory OPA rules treat unknown values as failures. Exceptions are narrow and expire.
## Consequences
Some rules exist twice and must stay aligned. One [baseline file](../../baselines/controls.yaml) drives both the organization policies and the check on them.
## Security implications
Bypassing one layer does not disable the other. Rules without an organization policy depend on scans, which detect and do not prevent.
## Operational implications
Google supports dry-run mode only for managed and custom constraints and four older ones ([source](https://docs.cloud.google.com/resource-manager/docs/organization-policy/dry-run-policy)). Most of the baseline cannot use it. Existing organizations therefore need a check for conflicting resources before enforcement.
