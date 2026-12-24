# dns

Resolves Google API names to private addresses and records every lookup.

- **Inputs:** `project_id`, `name`, `network_id`, `google_api_domains`, `google_api_addresses` and `labels`.
- **Output:** `zones`.
- **Security:** zones are private to the one network. Lookups are logged, which adds to the logging cost.
- **Limit:** a network can have only one DNS policy. Google domains that are not listed still resolve to public addresses.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
