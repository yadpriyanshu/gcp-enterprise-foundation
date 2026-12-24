# workload-identity-federation

Creates one workload identity pool with one GitHub provider that trusts a single repository.

- **Inputs:** `project_id`, `project_number`, `github_repository_id`, `github_owner_id`, `framework_repository`, `framework_refs`, `environments`, and optional `workflows`, `branch` and `pool_id`.
- **Outputs:** `provider_name`, `environment_principals` and `attribute_condition`.
- **Security:** a token must match the numeric repository ID, numeric owner ID, branch, GitHub-hosted runner, a listed environment, and one of the listed reusable workflow files at an approved framework release (a full commit SHA or a protected `refs/tags/v*` tag). A prefix is never accepted, so unreviewed branches, new workflow files and commits that exist only in a fork cannot authenticate. The workflow SHA, run ID and actor ID are mapped as attributes so that audit logs show who asked for each token. Inputs are restricted so that none can add its own condition.
- **Why IDs:** GitHub uses one token issuer for everyone, and a deleted name can be registered by someone else.
- **Needs:** the IAM, STS and Service Account Credentials APIs.
- **Upgrades:** add the new release to `framework_refs` before customer workflows move to it, and remove the old one afterwards. That needs a bootstrap apply by a customer administrator.
- **Recovery:** if the repository is recreated or moves to another owner, its IDs change and a customer administrator must update them.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested with mocks. **The condition has not been tested with real GitHub tokens.**
