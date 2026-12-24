variable "customer" {
  description = "Validated customer configuration from foundationctl, which also fills in the default folder names. Only the parts this root uses are declared."
  type = object({
    spec = object({
      organization = object({ organization_id = string })
      hierarchy = object({
        display_names       = map(string)
        existing_folder_ids = optional(map(string), {})
        additional_folders = map(object({
          display_name       = string
          parent             = optional(string)
          existing_folder_id = optional(string)
        }))
      })
    })
  })

  validation {
    condition = toset(keys(var.customer.spec.hierarchy.display_names)) == toset([
      "networking", "nonproduction", "production", "sandbox", "security",
    ])
    error_message = "The five foundation folders are mandatory, because later stages depend on them."
  }

  validation {
    condition = length(setintersection(
      keys(var.customer.spec.hierarchy.display_names),
      keys(var.customer.spec.hierarchy.additional_folders),
    )) == 0
    error_message = "An additional folder cannot replace a foundation folder."
  }
}
