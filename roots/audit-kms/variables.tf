variable "customer" {
  description = "Validated customer configuration from foundationctl. Only the parts this root uses are declared."
  type = object({
    metadata = object({ customer_id = string })
    spec = object({
      gke          = object({ enabled = bool, environments = list(string) })
      organization = object({ organization_id = string })
      regions      = object({ primary = string })
      backup       = object({ cross_region = bool, location = optional(string) })
      projects     = object({ cost_center = string, owner = string })
      audit_logs   = object({ retention_days = number, lock_retention = bool })
    })
  })
}

variable "interfaces" {
  description = "Published outputs of earlier roots."
  type = object({
    projects = object({ project_ids = map(string), project_numbers = map(string) })
  })
}
