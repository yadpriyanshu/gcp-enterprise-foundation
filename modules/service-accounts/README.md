# service-accounts

Creates service accounts and lets specific GitHub environments use them. It has no way to create a key.

- **Inputs:** `project_id`, and `accounts`, a map from account ID to display name and optional `impersonators`.
- **Outputs:** `emails` and `members`, by account ID.
- **Security:** an impersonator must be a `principalSet` limited to one attribute value. A whole pool or a public member is rejected.
- **Needs:** the IAM API, and permission to create service accounts and set their IAM policy.
- **Recovery:** a deleted account can be restored for a limited time. A new account with the same name does not inherit the old one's access.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested with mocks; not deployed.
