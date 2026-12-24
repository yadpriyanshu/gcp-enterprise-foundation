variable "customer" {
  description = "Validated customer configuration from foundationctl. Only the parts this root uses are declared."
  type = object({
    spec = object({
      organization = object({
        organization_id       = string
        directory_customer_id = string
        existing_policies     = list(string)
      })
      regions = object({ allowed = list(string) })
    })
  })
}

variable "exceptions" {
  description = "Approved, unexpired exceptions from foundationctl."
  type = list(object({
    control        = string
    scope          = string
    allowed_values = optional(list(string))
  }))
}

variable "identity_project_id" {
  description = "Project that holds the deployment accounts, from pipeline.yaml."
  type        = string
}
