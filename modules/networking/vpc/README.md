# vpc

Creates one private network with its subnets and routes.

- **Inputs:** `project_id`, `name`, `description`, `subnets`, `flow_log_sampling`, `google_api_ranges` and `internet_route`.
- **Outputs:** `network_id` and `subnets` (ID, region and names of secondary ranges).
- **Closed by default:** the internet route that GCP creates is removed. Only Google APIs are reachable unless `internet_route` is on.
- **Always on:** flow logs and private access to Google APIs in every subnet.
- **Permanent:** the names, regions and ranges of the network and its subnets. Terraform cannot delete them. Secondary ranges can be added later.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
