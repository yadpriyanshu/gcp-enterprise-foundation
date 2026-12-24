# billing-export

Creates the BigQuery dataset that receives a billing account's cost data.

- **Inputs:** `project_id`, `location`, and optional `dataset_id` and `labels`.
- **Outputs:** `dataset_id` and `location`.
- **Not included:** switching the export on. Google documents that only for the console ([source](https://docs.cloud.google.com/billing/docs/how-to/export-data-bigquery-setup)).
- **Access:** Google adds `billing-export-bigquery@system.gserviceaccount.com` as an owner. Do not remove it, or data stops arriving. The module leaves dataset access alone for that reason.
- **Expiry:** none. Deleted cost data cannot be exported again.
- **Encryption:** Google's default keys.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
