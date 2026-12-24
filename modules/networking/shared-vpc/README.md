# shared-vpc

Shares a network with other projects, one named subnet at a time.

- **Inputs:** `host_project_id`, `subnet_regions`, and `service_projects`, a map to `project_id`, `project_number`, `subnets` and optional `clusters`.
- **Output:** `service_projects`.
- **Access:** only the Google account that creates machines for a project gets Compute Network User, and only on the listed subnets. With `clusters`, Google's cluster account gets the same. People get nothing here.
- **Removing a project** stops it from creating machines in the network. GCP refuses while it still has some there.
- **Protected from:** the host project can no longer be deleted while it shares a network.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
