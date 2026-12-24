# Implementation status

Last updated 23 December 2026.

| Area | Status |
|---|---|
| Architecture documents | Written; 13 decision records still proposed |
| Pinned toolchain and pull request checks | IMPLEMENTED; checks pass locally, the GitHub workflow has never run |
| Bootstrap, state and federation | UNIT TESTED with mocks; live behaviour PENDING EXTERNAL ACCESS |
| Organization factory | Hierarchy, policies and projects with billing links UNIT TESTED |
| IAM factory | Service accounts, node accounts and access grants UNIT TESTED; other workload accounts NOT STARTED |
| Network factory | Shared networks, NAT, firewall and DNS UNIT TESTED; VPN and Private Service Connect NOT STARTED |
| Security and governance factory | Encryption keys, security findings, secrets and image repositories UNIT TESTED; VPC Service Controls, Cloud Armor and image signing NOT STARTED |
| GKE factory | Private regional clusters, node pools, image rules and encrypted secrets UNIT TESTED; cluster alerts, image signing and fleets NOT STARTED |
| Observability factory | Audit log collection, alerts and one dashboard UNIT TESTED; central operational logs, uptime checks and service-level objectives NOT STARTED |
| FinOps factory | Budget and dataset for cost data UNIT TESTED; switching the export on is a manual step, which verification checks |
| Backup and recovery factory | Cluster backups to a separate project UNIT TESTED; recovery runbook written, never rehearsed; database and storage backups NOT STARTED |
| Drift and compliance scans | UNIT TESTED against a local fake Google Cloud; the workflow is linted and has never run on GitHub |
| Verification of a deployed foundation | UNIT TESTED against a local imitation of Google Cloud; never run |
| Customer registration and GitHub settings check | UNIT TESTED against a local imitation of GitHub; never run on GitHub |
| `foundationctl` | Validation, stage order, registration and registry UNIT TESTED; starting deployments from the command line, status and decommissioning NOT STARTED |
| Plan and apply logic | UNIT TESTED with real Terraform against a local fake Google Cloud |
| Plan, apply, validate, scan and verify workflows, customer and registry repository templates | IMPLEMENTED; linted, never run on GitHub |
| Policies | UNIT TESTED for the 12 required detections |

Nothing has been deployed. No GCP or GitHub resource was created.
