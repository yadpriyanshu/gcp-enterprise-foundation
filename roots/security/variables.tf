variable "customer" {
  description = "Validated customer configuration from foundationctl. Only the parts this root uses are declared."
  type = object({
    metadata = object({ customer_id = string })
    spec = object({
      gke          = object({ enabled = bool, environments = list(string), allowed_images = list(string) })
      organization = object({ organization_id = string })
      regions      = object({ primary = string })
      projects     = object({ cost_center = string, owner = string })
      access       = object({ groups = object({ security_admins = optional(string) }) })
      security = object({
        scc_tier               = string
        vulnerability_scanning = bool
        secrets                = map(object({ readers = list(object({ project = string, account = string })) }))
        image_repositories = map(object({
          readers = list(object({ project = string, account = string }))
          writers = list(object({ project = string, account = string }))
        }))
      })
    })
  })
}

variable "interfaces" {
  description = "Published outputs of earlier roots: projects and audit-kms."
  type        = any
}
