# ADR-009: Shared VPC default network profile

**Status:** Proposed, awaiting review
**Date:** 23 December 2026

## Context
Most customers need central network control across several projects.
## Problem
Which topology is the default?
## Alternatives
- **A VPC per project.** Strong separation, repeated work and difficult connectivity.
- **Hub-and-spoke.** Suits inspection and complex connectivity, with more cost and routing work.
- **Shared VPC.**
## Decision
Default to one Shared VPC each for production and non-production, not connected to each other. Hub-and-spoke is a later optional profile.
## Consequences
Changing profile after workloads exist is a migration, so the choice is confirmed at onboarding.
## Security implications
Application teams use named subnets and cannot change routes or firewall rules.
## Operational implications
Address ranges need early planning. Host projects are critical and protected from deletion.
