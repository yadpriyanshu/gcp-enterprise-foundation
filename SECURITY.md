# Security policy

## Report a vulnerability

**Do not open a public issue or pull request for a security problem.**

Report it privately through [GitHub's private vulnerability reporting](https://github.com/yadpriyanshu/gcp-enterprise-foundation/security/advisories/new). Include:

- the file, module or workflow affected
- how to reproduce it, or a proof of concept
- what an attacker could do with it

Never include real credentials, Terraform state, plan files or customer data in a report.

## Supported versions

The project is in early development and has no releases. Only the `main` branch receives fixes.

## Scope

In scope: the Terraform modules and roots, the policies, `foundationctl`, the scripts, and the GitHub workflows and templates in this repository.

The design's known risks are in the [threat model](docs/security/threat-model.md) and [known limitations](docs/KNOWN_LIMITATIONS.md).
