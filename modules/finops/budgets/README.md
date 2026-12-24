# budgets

Creates one monthly budget for an organization and emails people as spending approaches it.

- **Inputs:** `billing_account_id`, `organization_id`, `project_id`, `name`, `amount`, `currency`, `thresholds`, and optional `emails` and `labels`.
- **Output:** `budget_id`.
- **It never stops spending.** It only sends email, and cost data can arrive hours late.
- **Emails:** one for each threshold, and one when Google forecasts that the month will go over. Billing administrators and users of the account always receive them. `emails` adds up to five more.
- **Scope:** only this organization, after credits. Other things paid from the same account are not counted.
- **Currency:** must be the billing account's own, or Google refuses the budget.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
