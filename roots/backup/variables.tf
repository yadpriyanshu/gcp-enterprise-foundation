variable "customer" {
  description = "Validated customer configuration from foundationctl. Only the parts this root uses are declared."
  type = object({
    metadata = object({ customer_id = string })
    spec = object({
      projects = object({ cost_center = string, owner = string })
      regions  = object({ primary = string })
      gke      = object({ environments = list(string) })
      backup = object({
        profile          = string
        cross_region     = bool
        location         = optional(string)
        retention_days   = number
        delete_lock_days = number
      })
    })
  })
}

# A root name with a slash cannot appear in a type.
variable "interfaces" {
  description = "Published outputs of earlier roots."
  type        = any
}
