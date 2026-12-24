# iam-bindings

Gives members single roles on folders and projects.

- **Input:** `grants`, a map from a unique key to `scope` (`folders/<number>` or `projects/<id>`), `role` and `member`.
- **Output:** `scopes`, the folder or project of each grant.
- **Security:** only service accounts and groups are accepted. Single people, public members, basic roles and organization-wide grants are rejected.
- **Other access:** each grant is added on its own, so access managed by Google or the customer is left alone. The module also does not notice it.
- **Safe changes:** adding or removing a grant. Changing a key removes the grant and adds it again, which briefly interrupts access.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
