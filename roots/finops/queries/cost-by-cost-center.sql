-- Cost after credits, by the cost_center label that every project carries. Replace PROJECT_ID.
SELECT
  invoice.month,
  (SELECT value FROM UNNEST(project.labels) WHERE key = 'cost_center') AS cost_center,
  service.description AS service,
  currency,
  ROUND(SUM(cost) + SUM(IFNULL((SELECT SUM(credit.amount) FROM UNNEST(credits) AS credit), 0)), 2) AS net_cost
FROM `PROJECT_ID.billing_export.gcp_billing_export_v1_*`
GROUP BY month, cost_center, service, currency
ORDER BY month DESC, net_cost DESC;
