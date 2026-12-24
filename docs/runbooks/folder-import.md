# Adopt an existing folder

> **Never rehearsed.** Tested only with mocked providers. Try it in a test organization first.

**Who:** the customer, through a pull request reviewed like any other change.

Use this when:

- the customer already has a folder that the foundation should manage, or
- a run stopped after Google created a folder but before Terraform recorded it. The next run then fails because the name is taken.

The pipeline adopts a folder through Terraform's `import`, so nobody needs to write state by hand.

## 1. Find the folder's number

```bash
gcloud resource-manager folders list --organization=ORGANIZATION_ID
gcloud resource-manager folders list --folder=PARENT_FOLDER_ID   # for a nested folder
```

Check its parent and display name. Adoption keeps the folder where it is and then sets the name in `customer.yaml`.

## 2. Name it in `customer.yaml`

For a mandatory folder (`security`, `networking`, `production`, `nonproduction`, `sandbox`):

```yaml
spec:
  hierarchy:
    existing_folder_ids:
      production: "123456789012"
```

For an additional folder:

```yaml
spec:
  hierarchy:
    additional_folders:
      payments:
        display_name: Payments
        parent: production
        existing_folder_id: "123456789012"
```

Validation refuses the same folder twice.

## 3. Deploy the `hierarchy` stage

The plan shows the folder as **imported**, possibly with an update to its name. It must show no `delete` or `replace`. If it does, stop: the folder's parent differs from `customer.yaml`.

## 4. Afterwards

- [ ] The next plan of `hierarchy` shows no changes.
- [ ] The `existing_folder_ids` entry can stay. Once the folder is in state, it changes nothing.
- [ ] Review access that was given directly on the folder before adoption. The foundation does not remove it, but the scan reports powerful roles.
