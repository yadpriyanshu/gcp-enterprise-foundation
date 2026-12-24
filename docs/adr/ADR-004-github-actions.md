# ADR-004: GitHub Actions as the CI/CD engine

**Status:** Accepted by the product owner
**Date:** 23 December 2026

## Context
The platform needs plan, approval and apply workflows without running its own service.
## Problem
What executes deployments, and how is approval enforced?
## Alternatives
- **Cloud Build in each customer organization.** Better isolation, more to maintain and a weaker review experience.
- **Self-hosted Atlantis or similar.** A shared service holding access to every customer.
- **GitHub Actions on the Team plan.** Lacks required reviewers for private repositories ([source](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)).
- **GitHub Actions on Enterprise Cloud.**
## Decision
Use GitHub Actions on Enterprise Cloud with protected environments. A platform reviewer other than the author approves. A customer may require its own approver as well.
## Consequences
Enterprise licensing is a prerequisite. GitHub's page states which plans lack the feature and does not name Enterprise outright, so the gate must be tested before use.
## Security implications
Self-review and administrator bypass are disabled. Requiring *both* parties needs care: GitHub accepts one approval from an environment's reviewer list, so dual approval needs two environments in sequence or an equivalent rule, proven in M1.
## Operational implications
A GitHub outage stops deployments but not customer workloads. A documented emergency path uses break-glass access.
