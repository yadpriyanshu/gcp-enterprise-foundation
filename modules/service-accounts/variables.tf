variable "project_id" {
  description = "Project that holds the service accounts."
  type        = string
}

variable "accounts" {
  description = "Service accounts by account ID, each with the federated principals allowed to use it. Impersonators are keyed by a fixed name, because principals may be unknown until apply."
  type = map(object({
    display_name  = string
    impersonators = optional(map(string), {})
  }))

  validation {
    condition     = alltrue([for id in keys(var.accounts) : can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", id))])
    error_message = "Account IDs must be 6 to 30 lowercase letters, digits or hyphens, starting with a letter."
  }

  validation {
    condition = alltrue(flatten([
      for account in values(var.accounts) : [
        for member in values(account.impersonators) :
        can(regex("^principalSet://iam\\.googleapis\\.com/projects/[0-9]+/locations/global/workloadIdentityPools/[a-z0-9-]+/attribute\\.[a-z_]+/[^/*]+$", member))
      ]
    ]))
    error_message = "Impersonators must be principalSet identifiers limited to one attribute value. A whole pool is not allowed."
  }
}
