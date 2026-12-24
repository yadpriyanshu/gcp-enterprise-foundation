# cluster

Creates one regional, private Kubernetes cluster without nodes. Add them with [node-pool](../node-pool/README.md).

- **Inputs:** `project_id`, `name`, `location`, `network_id`, `subnet_id`, `pods_range_name`, `services_range_name`, `secrets_key_id`, `node_service_account`, `release_channel`, `maintenance_window`, `labels`, and optional `admin_access` and `admin_ranges`.
- **Outputs:** `cluster_id`, `name`, `workload_pool`.
- **Fixed on:** private nodes, no public control plane address, workload identities, encrypted secrets, image rules, network policy enforcement, shielded nodes, system and workload logs.
- **Rejects:** a zone instead of a region, public ranges, and the default service account.
- **Image rules:** the cluster obeys the project's Binary Authorization policy, which allows everything until [supply-chain](../../security/supply-chain/README.md) replaces it.
- **Permanent:** name, region, network and ranges. Terraform cannot delete the cluster.
- **First pool:** Google creates one and Terraform removes it at once. Newer versions can start without it, but the Stable channel did not offer one of them in December 2026. The provider therefore prints a deprecation warning.
- **Why not Google's module:** it offers hundreds of settings, many of which would weaken a cluster.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
