-- Cost after credits, by project and month. Replace PROJECT_ID.
SELECT
  invoice.month,
  project.id AS project_id,
  currency,
  ROUND(SUM(cost) + SUM(IFNULL((SELECT SUM(credit.amount) FROM UNNEST(credits) AS credit), 0)), 2) AS net_cost
FROM `PROJECT_ID.billing_export.gcp_billing_export_v1_*`
GROUP BY month, project_id, currency
ORDER BY month DESC, net_cost DESC;
