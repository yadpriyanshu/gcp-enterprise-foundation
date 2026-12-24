# Onboard a customer

> **Never run for real.** Registration has only been tested against a local imitation of GitHub.

For the whole sequence, from an empty GitHub organization to a verified foundation, see [Deploy the landing zone](deployment.md).

**Who:** a platform operator who may create repositories, and an administrator of the customer's Google Cloud organization.

## Before the first customer

Do this once. `ORG` is the platform GitHub organization, on Enterprise Cloud.

1. Put the framework in `ORG/gcp-enterprise-foundation`, private, with its reviewed release on `main`. Under Settings, Actions, General, allow access from the organization's other repositories.
2. Create the teams `foundation-reviewers` and `security-reviewers`, with at least two people each. Keep administrators few: they can change every setting below.
3. Set up the registry, as its [README](../../templates/registry-repo/README.md) describes. It also starts the daily settings check.

## 1. Collect the configuration

Agree a `customer.yaml` with the customer, starting from the [example](../../examples/customers/customer-a.yaml). [Customer configuration](../architecture/06-customer-configuration.md) explains the fields. Check it:

```bash
uv run foundationctl customer validate customer.yaml
```

If the customer must approve deployments, also create the team `CUSTOMER-approvers`. Its members need seats in the GitHub organization.

## 2. Register

Use a clean checkout of the release. Its commit is the one the customer will run. Your GitHub sign-in needs the `repo`, `read:org` and `workflow` permissions.

First see whether everything needed exists. This changes nothing:

```bash
GH_TOKEN="$(gh auth token)" uv run foundationctl customer register customer.yaml --owner ORG --contact support@customer.example
```

Then run it again with `--apply`:

```bash
GH_TOKEN="$(gh auth token)" uv run foundationctl customer register customer.yaml --owner ORG --contact support@customer.example --apply
```

It creates the private repository `ORG/foundation-CUSTOMER`, fills it from the template, applies the [settings](../../baselines/github.yaml), compares them, and opens a pull request to the registry. It never deletes anything or replaces a file. If it stops, fix the cause and run it again.

**If it reports `can_admins_bypass`:** GitHub does not document that setting for its API. In each `apply-*` environment, and `customer-approval` if it exists, turn off "Allow administrators to bypass configured protection rules", then run the command again.

3. Review and merge the registry pull request.
4. Remove your own access to the new repository, which GitHub gave you as its creator:

```bash
gh api --method DELETE repos/ORG/foundation-CUSTOMER/collaborators/YOUR_LOGIN
```

## 3. Bootstrap

The customer's administrator follows the [bootstrap instructions](../../bootstrap/README.md). `bootstrap.tfvars` in the new repository already holds the input, including the GitHub IDs. They add the resulting `pipeline.yaml` through a pull request.

Until then, deployments are refused and scans do nothing.

## 4. Deploy

Deploy each root in order, as the customer repository's README describes. Then start **Scan** once by hand, and [verify the foundation](verification.md).

## 5. Keep the registry current

Change `state` through a pull request at each step: `VALIDATED`, `BOOTSTRAPPED`, `ONBOARDING`, `ACTIVE`. Steps cannot be skipped. Entries are never deleted.
