variable "customer" {
  description = "Validated customer configuration from foundationctl. Only the parts this root uses are declared."
  type = object({
    metadata = object({ customer_id = string })
    spec = object({
      organization = object({ organization_id = string, billing_account_id = string })
      regions      = object({ primary = string })
      projects     = object({ cost_center = string, owner = string })
      finops = object({
        budget_amount    = number
        currency         = string
        alert_thresholds = list(number)
        alert_emails     = list(string)
        export_location  = optional(string)
      })
    })
  })
}

variable "interfaces" {
  description = "Published outputs of earlier roots."
  type = object({
    projects = object({ project_ids = map(string) })
  })
}
