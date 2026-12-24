variable "customer" {
  description = "Validated customer configuration from foundationctl. Only the parts this root uses are declared."
  type = object({
    metadata = object({ customer_id = string })
    spec = object({
      organization = object({ organization_id = string, billing_account_id = string })
      gke          = object({ enabled = bool, environments = list(string) })
      security     = object({ vulnerability_scanning = bool, image_repositories = map(object({})) })
      projects = object({
        id_suffix   = string
        cost_center = string
        owner       = string
        additional = map(object({
          display_name        = string
          folder              = string
          environment         = string
          application         = string
          apis                = list(string)
          cost_center         = optional(string)
          owner               = optional(string)
          existing_project_id = optional(string)
        }))
      })
    })
  })
}

variable "interfaces" {
  description = "Published outputs of earlier roots."
  type = object({
    hierarchy = object({ folder_ids = map(string) })
  })
}
