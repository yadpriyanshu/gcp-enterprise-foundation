# ADR-017: Terraform roots live only in the framework

**Status:** Proposed, awaiting review
**Date:** 23 December 2026

## Context
A customer's jobs need the framework's Terraform code, policies and tools. The framework repository is private.
## Problem
How do customer jobs get that code without a stored credential, and where do Terraform roots live?
## Alternatives
- **A deploy key or token in each customer repository.** A long-lived secret per customer.
- **Thin Terraform wrappers in each customer repository.** Every wrapper is code that runs with deployment access, and private module downloads need a credential.
- **Roots in the framework, delivered by a composite action.**
## Decision
Use the third option. Reusable workflows call a setup action through GitHub's `$/` reference, which always means the same repository and commit as the workflow ([source](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)). GitHub downloads it with its own short-lived token. Customer repositories hold configuration only.
## Consequences
One pinned commit fixes the workflows, roots, modules, policies and tool versions together. Customer-specific resources need a framework feature. The framework repository must allow Actions access from the organization's other repositories.
## Security implications
A customer repository cannot add Terraform code. Changing the pinned commit changes everything that runs, so security reviewers own the workflow files.
## Operational implications
The `$/` syntax is recent and unavailable on GitHub Enterprise Server. It has not been run yet, so the first live test must cover it.
