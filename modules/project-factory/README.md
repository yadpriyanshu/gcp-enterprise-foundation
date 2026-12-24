# project-factory

Creates projects in folders, links them to the customer's billing account and enables their APIs.

- **Inputs:** `billing_account_id`, and `projects`, a map from a permanent key to `project_id`, `name`, `folder_id`, `labels`, optional `apis` and `critical`.
- **Outputs:** `project_ids` and `project_numbers`, by project key.
- **Security:** every project is protected from deletion and has no default network. Critical projects also get a lien, which blocks deletion by anyone until it is removed.
- **Safe changes:** names, labels, adding projects and adding APIs. An API removed from the list stays enabled.
- **Unsafe changes:** a project ID can never change or be reused, even after deletion ([source](https://docs.cloud.google.com/resource-manager/docs/creating-managing-projects)). Terraform and the policies block a replacement.
- **Side effect:** the Google provider also enables the Compute Engine API on every project, to confirm that there is no default network.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
