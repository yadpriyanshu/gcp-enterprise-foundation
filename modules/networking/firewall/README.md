# firewall

Blocks and logs all traffic in and out of a network, except what is listed.

- **Inputs:** `project_id`, `name`, `network_id`, `internal_ranges`, `google_api_ranges`, `internet_https`, and `rules` for extra traffic.
- **Output:** `policy_id`.
- **Allowed out by default:** internal ranges, Google APIs, and HTTPS to the internet if `internet_https` is on.
- **Allowed in by default:** nothing, not even between machines in the same subnet.
- **Rejected:** inbound sources wider than /8, rules without a description, and priorities outside 1000 to 1999.
- **GKE:** the rules that GKE makes for itself are evaluated before this policy, so they keep working. The same is true of any other ordinary firewall rule, so only the networking account should be able to create them.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
