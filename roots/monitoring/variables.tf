variable "customer" {
  description = "Validated customer configuration from foundationctl. Only the parts this root uses are declared."
  type = object({
    metadata = object({ customer_id = string })
    spec = object({
      organization = object({ organization_id = string })
      projects     = object({ id_suffix = string, cost_center = string, owner = string })
      access       = object({ break_glass_accounts = list(string) })
      monitoring   = object({ alert_emails = list(string) })
      gke          = object({ enabled = bool })
      backup       = object({ profile = string })
    })
  })
}

variable "interfaces" {
  description = "Published outputs of earlier roots."
  type = object({
    projects  = object({ project_ids = map(string) })
    audit-kms = object({ audit_bucket_id = string })
    security  = object({ findings_topic_id = optional(string) })
  })
}
