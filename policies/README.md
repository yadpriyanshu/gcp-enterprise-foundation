# Policies

Rules that every Terraform plan must pass. Run them with [`check-plan.sh`](../scripts/check-plan.sh), which supplies the approved resource types, the customer's allowed regions and any approved exceptions.

**Status:** unit tested, and tested against a genuine offline plan. Not yet part of a deployment pipeline.

An unknown value is never treated as compliant.

| ID | Blocks | Can be excepted |
|---|---|---|
| `PLAN-INVALID`, `PLAN-INCOMPLETE` | Input that is not a complete, successful plan | No |
| `TYPE-UNAPPROVED` | Resource types not on the approved list | No |
| `CODE-EXECUTION` | Provisioners, and `external` or `http` data sources | No |
| `CRITICAL-DELETE` | Deleting or replacing a protected resource | No |
| `IAM-PUBLIC` | Access for everyone | No |
| `IAM-BASIC-ROLE` | Owner and Editor | No |
| `IAM-AUTHORITATIVE` | Replacing a whole IAM policy | No |
| `IAM-SA-KEY` | Service account keys | No |
| `IAM-WILDCARD` | Wildcard permissions in custom roles | No |
| `WIF-CONDITION` | Federation without numeric repository and owner IDs | No |
| `STORAGE-PUBLIC` | Buckets without public access prevention | Yes |
| `STORAGE-ACL` | Object or bucket ACLs | No |
| `NET-OPEN-INGRESS` | Ingress from very broad or missing sources | No |
| `NET-SUBNET` | Subnets without flow logs or private access to Google APIs | No |
| `NET-SHARING` | Sharing a network or subnet with anything not in customer.yaml, or across environments | No |
| `NET-DNS-PUBLIC` | Public DNS zones | No |
| `NET-DEFAULT` | Default networks and automatic subnets | No |
| `REGION` | Locations outside the customer's allowed regions | Yes |
| `LABELS` | Missing required labels | No |
| `DELETION-PROTECTION` | Critical resources without deletion protection | No |
| `CMEK` | Data labelled confidential or restricted without a customer-managed key | No |
| `IAM-GRANT` | Folder or project access for unlisted roles or unknown members | No |
| `ORG-POLICY` | Organization policies that differ from the baseline | Per control |
| `BILLING` | Projects paid from another billing account | No |
| `AUDIT-LOG` | Audit log sinks that are narrowed, disabled or sent elsewhere, and retention under 365 days | No |
| `FINDINGS` | Security findings that are narrowed, sent elsewhere or stored outside allowed regions | No |
| `SECRET-STORAGE` | Secrets outside allowed regions or without deletion protection | No |
| `SERVICE-ACCESS` | Access to a secret or image repository that is not in customer.yaml | No |
| `ALERTS` | Alerts whose filter or kind differs from the baseline, are switched off or reach nobody, and addresses not in customer.yaml | No |
| `COSTS` | Budgets that differ from customer.yaml or leave spending out, and cost data that expires, moves or changes access | No |
| `IMAGE-TAGS` | Image repositories whose tags can be moved | No |
| `KEY-ROTATION`, `KEY-DESTRUCTION` | Encryption keys that rotate less than every 90 days, or can be destroyed in under 30 days | No |
| `KEY-ACCESS` | Use of an encryption key by anyone but Google's cluster accounts, for `gke` and `backup`, and its backup accounts, for `backup` | No |
| `GKE-PRIVATE-NODES`, `GKE-PUBLIC-ENDPOINT`, `GKE-WORKLOAD-IDENTITY` | Insecure cluster settings | No |
| `GKE-CLUSTER`, `GKE-NODES` | Clusters and node pools that differ from customer.yaml or from the fixed settings | No |
| `GKE-IMAGES` | Image rules that allow a source not in customer.yaml | No |
| `BACKUP` | Backup plans that differ from customer.yaml, leave something out or are paused, and channels to any other project | No |

There are no advisory policies yet.

## Adding a rule

1. Write the rule using the helpers in [`lib/plan.rego`](lib/plan.rego). Require the safe value instead of looking for unsafe ones.
2. Test the compliant, violating and unknown cases, plus valid and expired exceptions if the rule allows them.
3. Add the attributes it reads to [`check_policy_schema.py`](../scripts/check_policy_schema.py), which confirms they exist in the provider.
