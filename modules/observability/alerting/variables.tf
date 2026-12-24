variable "project_id" {
  description = "Project that holds the log bucket, the alerts and the metrics scope."
  type        = string
}

variable "monitored_projects" {
  description = "Other projects whose metrics this project may see."
  type        = set(string)
}

variable "log_bucket" {
  description = "Full name of the log bucket to watch. It must be in the same project."
  type        = string
}

variable "emails" {
  description = "Addresses that receive every alert."
  type        = set(string)

  validation {
    condition     = length(var.emails) >= 1 && length(var.emails) <= 16
    error_message = "Google allows 1 to 16 addresses per alert, and an alert without one tells nobody."
  }
}

variable "log_alerts" {
  description = "Alerts on log entries by short name. Each one fires on a single matching entry or, with silence set, when none has matched for that long."
  type = map(object({
    title        = string
    severity     = string
    filter       = string
    silence      = optional(string)
    instructions = string
  }))

  validation {
    condition     = alltrue([for alert in values(var.log_alerts) : trimspace(alert.instructions) != "" && contains(["CRITICAL", "ERROR", "WARNING"], alert.severity)])
    error_message = "Every alert needs a severity and must say what to do."
  }
}

variable "metric_alerts" {
  description = "Alerts on other metrics by short name. They fire above zero or, with silence set, when data has been missing that long."
  type = map(object({
    title        = string
    severity     = string
    filter       = string
    period       = string
    silence      = optional(string)
    reducer      = optional(string, "REDUCE_SUM")
    group_by     = optional(list(string), [])
    instructions = string
  }))
  default = {}

  validation {
    condition     = alltrue([for alert in values(var.metric_alerts) : trimspace(alert.instructions) != "" && contains(["CRITICAL", "ERROR", "WARNING"], alert.severity)])
    error_message = "Every alert needs a severity and must say what to do."
  }

  validation {
    condition     = alltrue([for alert in values(var.metric_alerts) : contains(["REDUCE_SUM", "REDUCE_COUNT"], alert.reducer)])
    error_message = "Add the values with REDUCE_SUM, or count measurements with REDUCE_COUNT."
  }
}

variable "labels" {
  description = "Labels for the alerts and addresses."
  type        = map(string)
}
