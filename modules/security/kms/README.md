# kms

Creates one key ring and its encryption keys in a project that holds only keys.

- **Inputs:** `project_id`, `name`, `location` (a single region), `labels`, `keys`, a set of key names, and optional `users`, a map of key names to Google service accounts.
- **Output:** `key_ids`.
- **Rotation:** every 90 days. New data uses the new version. Old data is not re-encrypted, so old versions must stay.
- **Protected from:** deletion by Terraform. A key version destroyed by hand can be restored for 30 days. That period is fixed when the key is created.
- **Permanent:** names and region. Data encrypted with a destroyed key is lost for good.
- **Access:** only the accounts in `users` can encrypt and decrypt, each with its own key. People are rejected.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
