# node-pool

Adds a group of identical nodes to a cluster and lets it grow and shrink.

- **Inputs:** `project_id`, `location`, `cluster_name`, `name`, `machine_type`, `min_nodes`, `max_nodes`, `service_account`, `labels`, and optional `disk_size_gb`.
- **Output:** `name`.
- **Limits** count the whole pool, over all zones. The pool starts with one node per zone.
- **Fixed on:** private nodes, Secure Boot, integrity monitoring, automatic repair and upgrade. Workloads cannot read the node's credentials.
- **Upgrades** add one new node before removing an old one in each zone.
- **Rejects:** the default service account.
- **Drivers:** Secure Boot blocks kernel modules that are not signed, which affects some GPU and security software.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
