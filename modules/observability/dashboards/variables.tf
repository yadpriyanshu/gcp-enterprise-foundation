variable "project_id" {
  description = "Project that holds the dashboards. Its metrics scope decides what they can show."
  type        = string
}

variable "dashboards" {
  description = "Dashboards by short name. Each chart adds up all series that share the group_by labels."
  type = map(object({
    title = string
    charts = list(object({
      title    = string
      filter   = string
      group_by = optional(list(string), [])
      period   = optional(string, "3600s")
      aligner  = optional(string, "ALIGN_SUM")
      plot     = optional(string, "STACKED_BAR")
    }))
  }))

  validation {
    condition     = alltrue([for dashboard in values(var.dashboards) : length(dashboard.charts) > 0])
    error_message = "A dashboard needs at least one chart."
  }
}
