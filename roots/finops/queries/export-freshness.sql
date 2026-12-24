-- Shows whether cost data still arrives. Replace PROJECT_ID.
SELECT
  MAX(export_time) AS last_export,
  TIMESTAMP_DIFF(CURRENT_TIMESTAMP(), MAX(export_time), HOUR) AS hours_ago
FROM `PROJECT_ID.billing_export.gcp_billing_export_v1_*`;
