# organization-hierarchy

Creates folders under an existing organization, up to two levels deep.

- **Inputs:** `organization_id`, and `folders`, a map from a permanent key to `display_name` and optional `parent`.
- **Outputs:** `folder_ids`, by folder key.
- **Security:** every folder is protected from deletion. The folder's creator automatically becomes its Folder Admin, so the caller's account needs the deny policy that [bootstrap](../../bootstrap/main.tf) creates.
- **Safe changes:** adding a folder, or changing a display name.
- **Unsafe changes:** changing a key, or moving a folder between levels, would replace the folder. Terraform and the policies both block it. Moving a folder to another parent needs permission that pipelines do not have.
- **Limits:** GCP allows 300 folders per parent and 10 levels ([source](https://docs.cloud.google.com/resource-manager/docs/creating-managing-folders)).
- **Recovery:** if a run stops after GCP created a folder but before Terraform recorded it, the next run reports that the name is in use. The folder must then be imported.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
