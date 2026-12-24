# gke

Stage 11, optional. Builds one Kubernetes cluster for production, non-production or both. The `gke` account runs two separate roots: `gke/prod` and `gke/nonprod`. Each has its own project, state, plan and approval. Both use the code in [common](common/main.tf).

## What each cluster has

| Part | Setting |
|---|---|
| Place | Regional, so it survives the loss of one zone. In the environment's shared network |
| Addresses | Nodes and control plane have no public address |
| Kubernetes secrets | Encrypted with the customer's own `gke` key |
| Images | Only from the customer's own repositories and the sources listed in `customer.yaml`. Google's system images are always allowed |
| Nodes | Verified at boot, repaired and upgraded automatically, with an account that can only write logs and metrics and pull images |
| Workloads | Can have identities of their own, and cannot use the node's |
| Network policies | Enforced by the cluster. **None exist until the customer writes them**, so pods can reach each other |
| Logs and metrics | System and workload logs, system metrics and managed Prometheus |
| Versions | Chosen by the release channel. None is written in the code |

These settings are fixed. The policy check blocks a plan that changes them.

## Configuration

```yaml
spec:
  gke:
    enabled: true
    environments: [prod]
    location: asia-south1
    release_channel: REGULAR
    admin_access: private
    node_pools:
      general: { machine_type: e2-standard-4, min_nodes: 3, max_nodes: 9 }
    maintenance_window: { days: [SA, SU], start_time: "18:00", hours: 8 }
    allowed_images: ["registry.k8s.io/ingress-nginx/*"]
  access:
    groups:
      cluster_admins: gcp-cluster-admins@example.com
```

- `location` must be the primary region, because the encryption key is there.
- `node_pools` apply to every cluster. Limits count the whole pool, over all zones. Each new pool starts with one node per zone, usually three.
- `admin_access` is optional. See below.
- `maintenance_window` is optional and in UTC. The example shows the default. Google needs at least 48 hours in every 92 days, and every value that validation accepts gives that.
- `allowed_images` is optional. `*` matches one level and `**` matches all levels. List as little as possible.
- `cluster_admins` is optional. The group can do everything inside the clusters.

Each environment also needs a subnet named `gke` with the secondary ranges `pods` and `services`. Validation checks that all pools fit in it at full size. **The subnet and the region can never change.**

## Reaching the control plane

| `admin_access` | How it works | Needs |
|---|---|---|
| `private` (default) | An internal address, open to the environment's own ranges and to private connected networks | A machine or VPN in the network. This framework does not build a VPN |
| `dns` | A Google DNS name, reachable from the internet. Google checks identity and permission before the request reaches the cluster | Nothing more. Access depends on IAM alone |

It can be changed later without replacing the cluster.

## Before the first apply

A customer that adds a cluster to an existing foundation runs these again, in order:

1. [bootstrap](../../bootstrap/README.md), by a customer administrator, because the role lists and deny rules changed.
2. `projects`, which adds a project for each cluster and an account for its nodes. Remove the creator's Owner grant, as [described there](../projects/README.md#after-the-first-deployment).
3. `iam`, `audit-kms`, the matching `networking` root and `security`, which prepare access, the key, the subnet and the image rules.

The cluster stage refuses to run if the image rules are missing. A missing role or key grant makes the build fail.

If `iam`, `audit-kms` or `networking` fails because `container-engine-robot` does not exist, Google has not created its cluster account yet. Wait a few minutes and start a new run.

## Publishing an application

Google's cluster account cannot change the shared network's firewall. A load balancer or Ingress may therefore wait for a rule. Add it under `firewall_rules` in the [networking](../networking/README.md) settings.

## Recovery

- **The cluster failed while being created.** Terraform wants to replace it, and the next run is blocked. A customer administrator looks at the cluster, turns off its deletion protection, deletes it and starts a new run. Do this only if nothing runs in it yet.
- **An upgrade causes trouble.** Do not count on going back to an earlier minor version. Use `STABLE` or a maintenance window in quiet hours, and let non-production upgrade first.
- **A workload is refused because of its image.** The refusal is in the cluster project's audit log. Push the image to the customer's own repository, or list its source.

## What it does not cover

- Backups come from the [backup stage](../backup/README.md). They do not prove that application data can be restored.
- The image rules check where an image comes from, not who built it. Nothing is signed. Someone who can create pods can bypass the rules with Google's break-glass label, which is recorded in the audit log but raises no alert.
- No alerts for clusters, no fleet, no GPU pools and no Autopilot.
- Changing a pool's name replaces it. Its workloads move only if another pool has room.
- Clusters cost money from the first minute: a management fee, nodes, disks and logs.

**Publishes:** `cluster_id`, `workload_pool`.

**Status:** tested through the full pipeline against a local imitation of Google's API. Not run against GCP. No node has started, and no workload has run.
