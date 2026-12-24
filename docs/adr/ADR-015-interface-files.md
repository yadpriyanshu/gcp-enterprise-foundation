# ADR-015: Published interface files between roots

**Status:** Proposed, awaiting review
**Date:** 23 December 2026

## Context
Later roots need identifiers created by earlier ones.
## Problem
How are values passed without exposing state?
## Alternatives
- **`terraform_remote_state`.** Built in, but the reader needs access to the entire state.
- **Data source lookups.** No shared file, but they rely on names and hide dependencies.
- **Copying values into YAML.** Error-prone.
- **Small versioned JSON files.**
## Decision
Each root publishes identifiers to a dedicated bucket in the customer's state project. Consumers validate them against a schema.
## Consequences
An extra artifact must be published and versioned. A file can be out of date if publishing fails, so publishing is part of verification.
## Security implications
Consumers see only what is published. Write access to an interface file could redirect a downstream stage, so only the producing account may write it.
## Operational implications
Cross-root dependencies are visible and testable.
