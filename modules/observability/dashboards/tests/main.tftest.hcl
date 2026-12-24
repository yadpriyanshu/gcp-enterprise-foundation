mock_provider "google" {}

variables {
  project_id = "customer-a-logs-x1"
  dashboards = { main = { title = "Main", charts = [for name in ["a", "b", "c"] : { title = name, filter = "metric.type=\"${name}\"" }] } }
}

run "places_charts_side_by_side" {
  assert {
    condition     = jsonencode([for tile in jsondecode(google_monitoring_dashboard.this["main"].dashboard_json).mosaicLayout.tiles : [tile.xPos, tile.yPos]]) == jsonencode([[0, 0], [24, 0], [0, 16]])
    error_message = "Charts must not overlap."
  }
}

run "needs_a_chart" {
  command = plan
  variables {
    dashboards = { main = { title = "Main", charts = [] } }
  }
  expect_failures = [var.dashboards]
}
