# secret-manager

Creates empty secrets and controls who can read each one.

- **Inputs:** `project_id`, `location`, `labels`, `value_managers`, and `secrets`, a map of names to `readers`.
- **Output:** `secret_ids`.
- **No values:** there is no input for one. Terraform would keep it in readable form in its state and plans.
- **Two kinds of access:** service accounts read the secrets listed for them. Groups in `value_managers` add values to every secret but cannot read them.
- **Permanent:** the name and region. Terraform cannot delete a secret, and a destroyed value can be recovered for 30 days.
- **Limit:** values are stored in one region, so a regional outage makes them unavailable. Google's own keys encrypt them.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
