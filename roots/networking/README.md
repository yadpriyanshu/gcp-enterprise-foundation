# networking

Stage 7. Builds the shared networks. The `networking` account runs two separate roots: `networking/prod` and `networking/nonprod`. Each has its own state, plan and approval, and nothing connects the two networks. Both use the code in [common](common/main.tf).

## What each network has

| Part | Setting |
|---|---|
| Subnets | As listed in `customer.yaml`, with flow logs |
| Google APIs | Reached over private addresses, without the internet |
| Outbound internet | HTTPS only, through Cloud NAT. Off when `nat_enabled` is false |
| Other traffic out | Blocked and logged, except to the customer's own and connected ranges |
| Traffic in | **All blocked and logged**, including between machines in one subnet, until a rule allows it |
| DNS | Every lookup recorded |

## Configuration

```yaml
spec:
  network:
    flow_log_sampling: 0.5
    nat_enabled: true
    environments:
      prod:
        cidrs: ["10.0.0.0/16"]
        subnets:
          app: { range: 10.0.0.0/20 }
          gke:
            range: 10.0.16.0/20
            secondary_ranges: { pods: 10.0.128.0/17, services: 10.0.32.0/20 }
        firewall_rules:
          office-to-app:
            description: Office network to the web application.
            direction: ingress
            priority: 1000
            from: ["192.168.10.0/24"]
            to: ["10.0.0.0/20"]
            protocol: tcp
            ports: ["443"]
```

> **Plan subnets carefully.** Their names, regions and ranges are permanent here, because changing one means deleting everything in it. Leave room to add more. GKE gives each node 256 pod addresses by default, so a /17 for pods allows about 128 nodes.

Validation rejects ranges that overlap, fall outside the environment, are smaller than /29, or collide with `172.17.0.0/16`, which containers often use.

## Letting a project use the network

Add `subnets` to a project under `spec.projects.additional`:

```yaml
shop:
  display_name: Web shop
  folder: production
  environment: prod
  application: shop
  apis: [compute.googleapis.com]
  subnets: [app]
```

The project joins the network of its own environment and may use only the listed subnets. It cannot change routes, firewall rules or subnets. Clusters join in the same way, with the subnet named `gke`. The [gke root](../gke/README.md) explains what they need.

People who create machines by hand still need Compute Network User on the subnet, which is not automated.

## Before the first apply

A customer adopting this stage after an earlier version of the `iam` root must apply `iam` again first. It now lets the networking account attach projects in the Production and Non-production folders.

**Publishes:** `host_project_id`, `network_id`, `subnets`, `service_projects`.

**Not built:** VPN, Interconnect, Private Service Connect, reserved NAT addresses, custom DNS zones, and the restricted Google addresses that VPC Service Controls needs.

**Status:** tested through the full pipeline against a local imitation of Google's API. Not run against GCP. No traffic has been sent, so nothing yet proves that the firewall blocks it.
