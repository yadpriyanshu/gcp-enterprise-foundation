# organization-policies

Sets organization-wide policies, and lifts single ones for a named project or folder.

- **Inputs:** `organization_id`; `policies`, a map from constraint name to exactly one of `enforce`, `deny_all` or `allowed_values`; and optional `exceptions`, each with a `constraint` and a `scope`.
- **Outputs:** `enforced_constraints` and `exceptions`.
- **Security:** organization-wide policies are protected from deletion. An exception cannot cover the organization. It lifts the whole constraint for its scope, so keep the scope small.
- **Merging:** an exception replaces the organization's policy for its scope. Otherwise Google merges list policies, and a denial always wins.
- **Needs:** the Organization Policy API and Organization Policy Administrator.
- **Recovery:** creating a policy that already exists fails. Import it first, as the [org-policy root](../../roots/org-policy/README.md) does.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
