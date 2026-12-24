# hierarchy

Stage 2. Creates the folders that every later stage builds on. The `organization` account runs it.

| Key | Default name | Holds |
|---|---|---|
| `security` | Security | Audit logging, security operations and KMS projects |
| `networking` | Networking | Shared VPC host projects |
| `production` | Production | Production workloads |
| `nonproduction` | Non-production | Development, test and staging |
| `sandbox` | Sandbox | Experiments |

These five always exist. The Bootstrap folder is separate, and no pipeline manages it.

## Configuration

Optional, in `customer.yaml`:

```yaml
spec:
  hierarchy:
    display_names:
      production: Live
    additional_folders:
      payments:
        display_name: Payments
        parent: production
```

Without `parent`, an additional folder sits directly under the organization. Keys are permanent. Display names can change.

**Publishes:** `folder_ids`, by key.

**Existing organizations:** if a folder with the same name already exists under the organization, the apply fails for that folder and changes nothing else about it. Choose another name in `display_names`. Adopting an existing folder is not supported yet.

**Status:** tested through the full pipeline against a local imitation of Google's folder API. Not run against GCP.
