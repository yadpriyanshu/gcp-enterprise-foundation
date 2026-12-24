# security

Stage 8. Publishes serious security findings, and creates central places for secrets and container images in the security operations project. The `security` account runs it.

## What it creates

| Part | Setting |
|---|---|
| Security findings | Active findings of high or critical severity, from the whole organization, kept in a topic for 7 days |
| Secrets | Empty secrets, stored in the primary region. People add the values, never the pipeline |
| Container images | Repositories with fixed tags, scanned for vulnerabilities |
| Image rules | Clusters run images only from these repositories, and from `spec.gke.allowed_images`. They are set here so that the account that builds clusters cannot loosen them |

The [monitoring](../monitoring/README.md) stage emails people when a finding arrives. The email does not contain the finding. Without that stage, nobody is told.

## Configuration

```yaml
spec:
  security:
    scc_tier: standard
    vulnerability_scanning: true
    secrets:
      payment-api:
        readers: [{ project: shop, account: shop-app }]
    image_repositories:
      apps:
        readers: [{ project: shop, account: shop-app }]
        writers: [{ project: shop, account: shop-build }]
```

- `project` is a key under `spec.projects.additional`, and `account` is the name of a service account in it. **The account must already exist**, or the stage fails.
- `scc_tier` records which tier the customer activated. Use `none` if Security Command Center is not active. It cannot be changed back to `none` later.
- `vulnerability_scanning` costs money for every new image. Its API is switched on by the `projects` root once there is a repository, so apply `projects` first.
- The `security_admins` group can add values to every secret, but not read them. Without that group, a customer administrator must do it.

Every cluster can pull from every repository.

Secrets, repositories, image rules and the findings topic cannot be removed through the pipeline.

## Before the first apply

1. A customer administrator [activates Security Command Center](https://docs.cloud.google.com/security-command-center/docs/activate-scc-for-an-organization) for the organization. The Standard tier has no charge and is enough.
2. A customer that ran an earlier version applies bootstrap again, then `projects` and `iam`. All three changed for this stage. After adding a repository or a cluster, run this stage again before using it.

If Security Command Center is not active, only that part fails. Activate it and run the stage again.

**Publishes:** `findings_topic_id`, `secret_ids`, `image_repository_urls`, `protected_cluster_projects`.

**Not built:** VPC Service Controls, Cloud Armor, image signing, secret rotation, and encryption with the customer's own keys.

**Status:** tested through the full pipeline against a local imitation of Google's API. Not run against GCP.
