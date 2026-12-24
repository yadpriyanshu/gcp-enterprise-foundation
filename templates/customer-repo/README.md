# Customer foundation

Configuration for one customer's GCP foundation. It contains no Terraform code and no secrets.

**Status:** the workflows are linted and their logic is unit tested. They have **never run on GitHub**.

| File | Purpose |
|---|---|
| `customer.yaml` | What to build |
| `exceptions.yaml` | Approved, expiring security exceptions |
| `bootstrap.tfvars` | Input for the bootstrap, written at registration |
| `pipeline.yaml` | Names produced by the bootstrap |

## Set up

Registration created this repository and its settings. Its settings are compared with the framework's baseline every day.

1. The customer's administrator runs the framework's bootstrap with `bootstrap.tfvars` from this repository.
2. They add the result as `pipeline.yaml`, through a pull request. Until then, deployments are refused and scans do nothing.

An apply stops if its environment has no reviewers.

## Deploy

1. Change `customer.yaml` through a pull request and merge it.
2. Open Actions, choose **Deploy**, and select one root. Roots must be deployed in order; the plan says which are missing.
3. Read the plan summary. Look first at anything deleted or replaced.
4. A reviewer who neither wrote the change nor started the run approves it, within 24 hours.

## Scan

**Scan** looks for changes made outside Terraform and for broken rules, twice a day. It changes nothing. If something needs attention, it opens an issue here and the customer gets an email. Act on it with the framework's drift runbook, `docs/runbooks/drift.md`.

- Registration chose the times in `.github/workflows/scan.yml`, so that customers do not all scan together. Keep them 12 hours apart.
- After the first deployment, start it once by hand and read the result. An alert notices missing scans only after one has worked.
- List the customer's own administrators in `spec.access.organization_admins`. Otherwise every scan reports them.

## Verify

**Verify** proves that the deployed foundation works: audit logs and cost data arrive, clusters have ready nodes, and backups succeed. Start it by hand after the last deployment and a clean scan, and again after every upgrade. The framework's `docs/runbooks/verification.md` explains the results.

## If a run fails

Start a **new** run. Re-running an old one is refused, because it would reuse the old approval. Terraform keeps whatever succeeded, and the new plan covers the rest. Nothing is destroyed automatically.
