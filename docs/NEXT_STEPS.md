# Next steps

## Review these first

1. [Threat T1](security/threat-model.md#t1-compromised-github-account): whether the shared GitHub organization is an acceptable residual risk.
2. The remaining proposed records in the [decision register](DECISIONS.md).

## Open decisions

| # | Question | Affects | Needed by |
|---|---|---|---|
| 1 | Which sectors and regulations apply to customers? | Residency, retention, log access | M1 |
| 2 | Can customers take their repository to their own GitHub organization when they leave? | Offboarding, licensing of framework code | M1 |
| 3 | Which default region and recovery pair? The examples assume `asia-south1` and `asia-south2`. | Policies, backup | M1 |
| 4 | Does Terraform's licence permit this product? | ADR-002 | Before commercial launch |
| 5 | Who provides support, and during which hours? | Alert routing, break-glass | M4 |

## Before the first push

- Make the GitHub repository private. It is public today, and these documents describe security weaknesses.
- Move it to the platform GitHub organization before any customer trusts it, because moving changes the owner ID.

## Access to arrange

- GitHub Enterprise Cloud.
- Two GCP test organizations on separate domains, each with billing.
- A person to act as each test customer's administrator.
- A security reviewer who is not the main author.

## Next

Registration and the settings check complete the offline part of M1. M4 is written: the `monitoring` and `finops` roots, and the drift and compliance scans. The `gke` and `backup` roots of M5 are written, and so is the verification stage. **No planned stage is left to write offline.** In a test organization, first confirm that:

- Google's log writer account exists before the first sink, and domain restriction lets it receive access;
- verification passes on a working foundation, and fails after each service is switched off by hand. It also covers a test event that reaches the audit bucket (OBS-01);
- a machine in a shared subnet reaches Google APIs and HTTPS sites, but nothing else, and a project is refused a subnet it was not given (NET-02);
- each alert fires on a real event and its email arrives, starting with a change of organization access and a security finding;
- the custom budget roles work when granted on the billing account, and a budget email arrives;
- domain restriction does not stop the billing export, and cost data arrives (FIN-01);
- the finops account can still change the dataset's labels while it is denied changing access;
- Google creates its cluster account soon enough after the API is enabled, and accepts the three grants for it;
- a cluster builds with a private address only, its nodes join, and `kubectl` works from inside the network and through the DNS name (GKE-01);
- a pod receives its own identity and not the node's (GKE-02), and an image from an unlisted source is refused;
- the gke account is refused deleting a cluster, and every other deployment account is refused using a service account;
- Google creates its backup account on request, and domain restriction lets it receive access;
- the backup account can create a plan for a cluster in another project with its narrow role, and a second run finds nothing to change;
- a backup completes with the customer's key in the other region (BAK-01), and a rehearsed restore brings back the data (BAK-02);
- a young backup cannot be deleted, and the failed-backup alert can be created before the first backup;
- a deliberate change by hand and an unmanaged public bucket are both found by the next scan (the exit test of M4), and an untouched foundation gives a clean one;
- the audit log shows the name of a saved scan record, and its alert email arrives;
- the asset inventory returns key types and organization policies as the scan expects, and its delay is measured;
- a security finding reaches the topic, and a service account can read only the secrets listed for it;
- networking works without the Compute Engine API in the identity project;
- the deny policy on the organization deployer does not prevent project creation or billing links;
- the custom project role is enough once the Owner grant is removed;
- the IAM deployer is refused a role that is not on the list, and every deployment account is refused reading a secret, decrypting, destroying a key, reading cost data, and deleting a log sink or an alert.

## Left in M1

| Work | Needs |
|---|---|
| Register a test customer, then weaken each setting by hand and see that the check finds it | GitHub Enterprise |
| Run the plan and apply workflows for real | GitHub Enterprise and a test organization |
| Run bootstrap; test prefix access, plan identity, dual approval and federation conditions | Test organizations and GitHub Enterprise |
| ISO-01, ISO-02, CICD-01, CICD-02, DR-01 | Two test organizations |
