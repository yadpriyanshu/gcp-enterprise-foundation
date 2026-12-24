# ADR-016: First-party modules, with Google's modules as reference

**Status:** Accepted by the product owner
**Date:** 23 December 2026

## Context
Google publishes the Cloud Foundation Toolkit, an example foundation and Cloud Foundation Fabric.
## Problem
Should the platform team build modules or adopt these?
## Alternatives
- **Adopt directly.** Fast, but interfaces, defaults and release timing are outside the platform team's control.
- **Wrap them.** Adds a layer and still carries upstream changes.
- **Fork.** Full control and full maintenance.
- **Build small modules, using theirs as reference.**
## Decision
Build first-party modules. Before writing each one, compare the upstream equivalent and record why it was not used. Adopt a pinned upstream module where it clearly fits.
## Consequences
More initial work, and a smaller, more consistent interface. The accepted trade-off is that adopting upstream might have shortened M2 and M3.
## Security implications
Fewer third-party dependencies in a privileged pipeline. The platform team owns finding and fixing its own mistakes.
## Operational implications
Provider upgrades are the platform team's responsibility.
