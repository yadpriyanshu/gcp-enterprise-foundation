# dashboards

Creates dashboards from a short list of charts.

- **Inputs:** `project_id` and `dashboards`.
- **Output:** `dashboard_ids`.
- **Charts:** two per row. Each one adds up all matching series, split by `group_by`.
- **What they can show:** only metrics of projects in the project's metrics scope. [alerting](../alerting/README.md) sets that up.
- **Edits in the console** are undone by the next apply.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
