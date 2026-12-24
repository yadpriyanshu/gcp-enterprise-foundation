resource "google_monitoring_dashboard" "this" {
  for_each = var.dashboards

  project = var.project_id
  dashboard_json = jsonencode({
    displayName = each.value.title
    mosaicLayout = {
      columns = 48
      # Two charts per row.
      tiles = [for index, chart in each.value.charts : {
        xPos   = index % 2 * 24
        yPos   = floor(index / 2) * 16
        width  = 24
        height = 16
        widget = {
          title = chart.title
          xyChart = {
            dataSets = [{
              plotType = chart.plot
              timeSeriesQuery = { timeSeriesFilter = {
                filter = chart.filter
                aggregation = {
                  alignmentPeriod    = chart.period
                  perSeriesAligner   = chart.aligner
                  crossSeriesReducer = "REDUCE_SUM"
                  groupByFields      = chart.group_by
                }
              } }
            }]
          }
        }
      }]
    }
  })
}
