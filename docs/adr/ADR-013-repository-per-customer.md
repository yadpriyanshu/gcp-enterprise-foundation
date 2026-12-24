# ADR-013: Framework repository plus one repository per customer

**Status:** Accepted by the product owner
**Date:** 23 December 2026

## Context
The prompt proposes one monorepo but also forbids a shared security boundary between customers.
## Problem
How is GitHub organized so customers stay isolated?
## Alternatives
- **One monorepo.** Simple, but all customers share write access, administrators and one repository ID, so federation must separate them by weaker claims.
- **A GitHub organization per customer.** Strongest, with higher licensing and administration effort.
- **A repository per customer.**
## Decision
Keep the framework in one repository. Give each customer a small private repository, trusted only by that customer's federation provider.
## Consequences
Hundreds of repositories need generated setup, settings checks and upgrades.
## Security implications
A compromised customer repository reaches one customer. **GitHub organization owners still reach all of them.** Customers needing more can use their own GitHub organization in a later version, which would need its own ADR.
## Operational implications
Repository settings can drift and must be checked. Offboarding archives or transfers a single repository; a transfer changes the owner ID, so federation must be updated.
