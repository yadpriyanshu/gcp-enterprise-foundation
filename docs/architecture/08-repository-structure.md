# Repository structure

**Status:** the framework repository exists and holds the parts built so far. Templates for the customer and registry repositories exist, but no such repository does.

## Framework repository

```text
gcp-enterprise-foundation/
├── .github/
│   ├── workflows/
│   │   ├── pr-validation.yml
│   │   ├── module-tests.yml
│   │   ├── release.yml
│   │   ├── reusable-validate.yml
│   │   ├── reusable-terraform-plan.yml
│   │   ├── reusable-terraform-apply.yml
│   │   ├── reusable-scan.yml            # drift and compliance
│   │   └── reusable-verify.yml          # proves that a deployment works
│   ├── actions/setup/    # installs foundationctl from the running commit
│   ├── CODEOWNERS
│   ├── dependabot.yml
│   └── pull_request_template.md
├── bootstrap/            # run by the customer administrator
├── modules/              # see the module document
├── roots/                # one composition per stage
├── policies/
│   ├── lib/  organization/  iam/  networking/  storage/  security/  gke/
│   ├── terraform/        # plan integrity and forbidden code
│   └── data/             # approved and protected resource types
├── schemas/              # customer, exception, interface and record schemas
├── baselines/            # versioned mandatory controls
├── orchestrator/         # foundationctl and its unit tests
├── templates/            # customer-repo and registry-repo
├── scripts/
├── tests/                # integration, isolation, recovery, end-to-end
├── docs/
├── pyproject.toml  Makefile  .pre-commit-config.yaml  .gitignore  README.md
```

## Customer repository

Generated from the template, private, and small enough to audit by eye.

```text
foundation-<customer_id>/
├── .github/
│   ├── workflows/        # thin callers pinned to a framework commit SHA
│   └── CODEOWNERS
├── customer.yaml
├── exceptions.yaml       # security reviewers own this file
├── bootstrap.tfvars      # input for bootstrap, no secrets
├── pipeline.yaml         # names produced by bootstrap, no secrets
└── README.md
```

It contains no Terraform. Roots and provider locks live in the framework, so a customer repository cannot introduce code that runs with deployment access ([ADR-017](../adr/ADR-017-roots-in-framework.md)).

## Registry repository

`foundation-registry/customers/<customer_id>.yaml` holds metadata only. It contains no organization secrets, resource inventory or findings about a customer's cloud. Its [workflows](../../templates/registry-repo/README.md) validate changes and compare the GitHub settings of every customer repository once a day.

## Changes from the prompt

| Prompt | Change | Reason |
|---|---|---|
| `deployments/customers/`, `customer-configs/` in one repository | A repository per customer | Isolation, [ADR-013](../adr/ADR-013-repository-per-customer.md) |
| `workflows/reusable/` | `.github/workflows/reusable-*.yml` | GitHub does not support subdirectories ([source](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)) |
| `workflows/templates/` | `templates/customer-repo/` | Kept with the rest of the template |
| Two schema folders | One `schemas/` | One source of truth |
| `policies/terraform/` | `policies/lib/` | Holds shared helpers for reading plans |
| Nothing for stage compositions | `roots/` | The prompt requires root modules but gives them no location |
| Nothing for mandatory controls | `baselines/` | The baseline needs its own version and owner |

## GitHub settings

The values for customer repositories are in [github.yaml](../../baselines/github.yaml). Registration applies them and a daily check compares them.

**All repositories:** protected default branch, required review by code owners, no self-approval, no force push, signed commits, secret scanning and push protection.

**Customer repositories:**

- One environment per apply identity: `apply-organization`, `apply-iam`, `apply-networking`, `apply-security`, `apply-gke`, `apply-observability`, `apply-finops`, `apply-backup`. Each has required reviewers, prevents self-review, disallows administrator bypass and accepts only the default branch.
- A `plan` environment restricted to the default branch, and `customer-approval` where the customer must approve.
- No stored cloud credentials.
- Workflow token permissions default to read-only, and each job requests what it needs.
- Actions limited to an approved list, pinned by full commit SHA.

These are settings, not files, so no pull request shows a change.

**How they are checked:** a workflow in the registry signs in to a read-only GitHub App with its own identity, so no key is stored. What GitHub does not show counts as not checked. GitHub hides who may bypass the branch rules, so the check reports each use of a bypass instead.

**Why a central check:** a workflow in the customer repository cannot read these settings, and whoever weakens the repository could switch it off.

Secret scanning and push protection need a paid licence for private repositories. The check mentions when they are off, but does not fail.

## Releases

Semantic versions with signed tags, checksums, a software bill of materials and an upgrade guide. Customers adopt a release through a generated pull request to their repository, in rings: internal test organization, pilot customers, then everyone else. No customer is upgraded without a reviewed plan.
