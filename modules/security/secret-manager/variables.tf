variable "project_id" {
  description = "Project that holds the secrets."
  type        = string
}

variable "location" {
  description = "Region that stores the values. It cannot be changed later."
  type        = string
}

variable "kms_key_id" {
  description = "Key that encrypts the values, in the same region. Secret Manager's service agent must be able to use it. Null uses Google's own key."
  type        = string
  default     = null

  validation {
    condition     = var.kms_key_id == null || strcontains(coalesce(var.kms_key_id, "-"), "/locations/${var.location}/")
    error_message = "The key must be in the same region as the values."
  }
}

variable "secrets" {
  description = "Secrets by name, with the service accounts that may read each one, and optionally the groups that may add its values instead of value_managers. There is no input for a value."
  type        = map(object({ readers = optional(set(string), []), value_managers = optional(set(string)) }))
  default     = {}

  validation {
    condition = alltrue(flatten([
      for secret in values(var.secrets) : [for member in secret.readers : startswith(member, "serviceAccount:")]
    ]))
    error_message = "Only service accounts may read a secret."
  }

  validation {
    condition = alltrue(flatten([
      for secret in values(var.secrets) : [for member in coalesce(secret.value_managers, []) : startswith(member, "group:")]
    ]))
    error_message = "Only groups may add the values of a secret."
  }
}

variable "value_managers" {
  description = "Groups that may add values to every secret, without reading them."
  type        = set(string)
  default     = []

  validation {
    condition     = alltrue([for member in var.value_managers : startswith(member, "group:")])
    error_message = "Must be groups."
  }
}

variable "labels" {
  description = "Labels for every secret."
  type        = map(string)
}
