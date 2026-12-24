# Customer registry

One small file for each customer. It holds the repository, its numeric IDs, the lifecycle state and support contacts. It never holds configuration, secrets or findings about their cloud.

**Status:** the workflows are linted and their logic is unit tested. They have **never run on GitHub**.

| Workflow | Purpose |
|---|---|
| Validate | Refuses invalid entries, changed IDs, skipped states and deleted customers |
| Check settings | Compares the GitHub settings of every customer repository with the baseline, once a day |

Customers are added by `foundationctl customer register`, which opens a pull request here. See the framework's `docs/runbooks/customer-onboarding.md`.

## Set up

1. Create a **private** repository named `foundation-registry` from this folder. Replace `PLATFORM_GITHUB_ORG` and `FRAMEWORK_COMMIT_SHA` in `.github/`.
2. Protect `main`: pull requests only, code owner review, the `validate` check required, no force pushes, no bypass. Give access to the two reviewer teams only.
3. Create the environment `check-settings`, limited to `main`.
4. Create a GitHub App in the same organization, for the daily check:
   - **private to the organization,** with no webhook;
   - repository permissions, all **read-only:** Actions, Administration, Dependabot secrets, Environments, Metadata, Secrets. "Secrets" shows names, never values;
   - a trust policy for workflow identities that accepts only this repository, its `main` branch and the `check-settings` environment. **Do not create a private key;**
   - installed on all repositories of the organization, so that new customers are included.
5. Save the app's client ID as the variable `SETTINGS_APP_CLIENT_ID` of that environment.
6. Start **Check settings** by hand and read the result.

GitHub does not tell anyone when a scheduled workflow stops running. Look here once a week, and after any quiet period.
