# Architecture overview

**Status:** proposed design, not implemented.

## System context

The platform team publishes a versioned framework. Each customer has a private repository that pins one framework release, and a GCP organization that trusts only that repository.

```mermaid
flowchart TB
  subgraph IF[Platform GitHub organization]
    FW[Framework repo: modules, policies, CLI, reusable workflows]
    CA[Customer A repo]
    CB[Customer B repo]
    REG[(Registry repo: metadata only)]
  end
  subgraph A[Customer A GCP organization]
    WA[Federation A] --> SA[Plan and apply accounts A]
    SA --> STA[(State, plans, records A)]
    SA --> RA[Foundation A]
  end
  subgraph B[Customer B GCP organization]
    WB[Federation B] --> SB[Plan and apply accounts B]
    SB --> STB[(State, plans, records B)]
    SB --> RB[Foundation B]
  end
  FW -->|pinned release| CA
  FW -->|pinned release| CB
  CA -->|OIDC, repo A ID only| WA
  CB -->|OIDC, repo B ID only| WB
  REG -. pulls sanitized status .-> CA
  REG -. pulls sanitized status .-> CB
```

**Why:** the customer boundary is a separate GCP organization, repository and federation provider. No GCP identity spans customers. The registry pulls status, so customer workflows never hold a credential for a shared system.

**What remains shared:** the GitHub organization. Its owners can alter any customer repository. This is the largest residual risk; see [threat T1](../security/threat-model.md#t1-compromised-github-account).

## Resource hierarchy

```mermaid
flowchart TB
  ORG[Customer organization]
  ORG --> BOOT[Bootstrap folder]
  ORG --> SEC[Security folder]
  ORG --> NET[Networking folder]
  ORG --> PRD[Production folder]
  ORG --> NPD[Non-production folder]
  ORG --> SBX[Sandbox folder]
  BOOT --> P1[State project]
  BOOT --> P2[CI/CD identity project]
  SEC --> P3[Audit logging project]
  SEC --> P4[Security operations project]
  SEC --> P12[Cost reporting project]
  SEC --> P5[KMS project]
  SEC --> P14[Backup project, if there are clusters]
  NET --> P6[Production network host]
  NET --> P7[Non-production network host]
  PRD --> P8[Application projects]
  PRD --> P9[Production cluster project, optional]
  NPD --> P13[Non-production cluster project, optional]
  NPD --> P10[Dev, test and staging projects]
  SBX --> P11[Sandbox projects]
```

**Why:** folders follow policy differences, not the customer's org chart. Bootstrap is separate because whoever controls it controls everything else. State and federation live in different projects, so access to one does not imply access to the other. Folder names and additional folders are configurable. The bootstrap folder and the five foundation folders cannot be removed.

## Network topology

Default profile: `shared_vpc`.

```mermaid
flowchart LR
  subgraph PROD[Production host project]
    PV[Production VPC]
    PN[Cloud NAT, controlled egress]
    PV --> PN
  end
  subgraph NONPROD[Non-production host project]
    NV[Non-production VPC]
    NN[Cloud NAT, controlled egress]
    NV --> NN
  end
  PA[Production service projects] --> PV
  NA[Non-production service projects] --> NV
  PV --> GAPI[Google APIs over private access]
  NV --> GAPI
  PN --> NET[Internet]
  NN --> NET
```

- There is no path between production and non-production by default.
- Instances have no external addresses. Outbound traffic uses NAT and egress firewall rules.
- Subnets have flow logs and Private Google Access. The flow-log sampling rate is configurable because it drives cost.
- VPN, Interconnect, Private Service Connect and hub-and-spoke are off by default. Network Connectivity Center is deferred.
- CIDR ranges are checked for overlap across every network the customer declares as connected, including on-premises ranges.

**Why Shared VPC:** it centralizes network control with fewer moving parts and lower cost than hub-and-spoke. See [ADR-009](../adr/ADR-009-shared-vpc.md).

## Security layers

```mermaid
flowchart TB
  L1[Before merge: schema, lint, scanners, policy tests on fixtures]
  L2[Before apply: policy check on the real plan, human approval]
  L3[At the API: organization policies, IAM limits, deny policies]
  L4[At runtime: firewall, private access, encryption, GKE controls]
  L5[After deployment: audit logs, SCC, drift and compliance scans]
  L1 --> L2 --> L3 --> L4 --> L5
  L5 -->|finding becomes a reviewed change| L1
```

**Why both OPA and organization policies:** OPA explains a violation early but sees only Terraform changes. Organization policies also stop console and API changes. Neither replaces the other.

## Observability

```mermaid
flowchart LR
  PRJ[All customer projects] --> SINK[Organization-level aggregated sinks]
  SINK --> AUD[(Audit bucket, protected retention)]
  SINK -.-> OPS[(Operational bucket, shorter retention, not built)]
  AUD --> LA[Log Analytics]
  OPS -.-> LA
  AUD --> ALERT
  PRJ --> MON[Monitoring metrics scope]
  MON --> ALERT[Alerts by email to the customer]
```

Logs stay in the customer's organization. The platform team receives counts and status only, unless the customer authorizes more in writing. BigQuery export is optional because Log Analytics covers most queries without a second copy.

## Delivery flow

```mermaid
sequenceDiagram
  actor E as Engineer
  participant R as Customer repo
  participant P as Plan job
  participant G as Customer GCP
  participant V as Reviewer
  participant A as Apply job
  E->>R: Pull request
  R->>R: Checks without cloud credentials
  E->>R: Merge after review
  R->>P: Start stage run
  P->>G: Authenticate as plan account
  P->>P: Plan, then evaluate mandatory policies
  P->>G: Store plan and digest in customer bucket
  P->>R: Post redacted summary and digest
  V->>R: Approve protected environment
  R->>A: Start apply
  A->>G: Authenticate as apply account
  A->>A: Check digest, commit, age, customer and stage
  A->>G: Apply the exact saved plan
  A->>G: Verify and write deployment record
```

If any check fails, the run ends as `STALE` or `REJECTED`. It never creates a replacement plan inside the same approval.
