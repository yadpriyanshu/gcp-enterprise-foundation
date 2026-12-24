variable "project_id" {
  description = "Project that holds only keys."
  type        = string
}

variable "name" {
  description = "Key ring name. It cannot be changed later."
  type        = string
}

variable "location" {
  description = "Region of the ring. It must match the region of the data, and cannot be changed later."
  type        = string

  validation {
    condition     = can(regex("^[a-z]+-[a-z]+[0-9]+$", var.location))
    error_message = "Must be a single region."
  }
}

variable "keys" {
  description = "Names of the encryption keys. They cannot be changed later."
  type        = set(string)

  validation {
    condition     = alltrue([for name in var.keys : can(regex("^[a-z][a-z0-9-]{0,61}[a-z0-9]$", name))])
    error_message = "Key names must be lowercase letters, digits or hyphens."
  }
}

variable "labels" {
  description = "Labels for every key."
  type        = map(string)
}

variable "users" {
  description = "Google service accounts that may encrypt and decrypt, by key name."
  type        = map(set(string))
  default     = {}

  validation {
    condition     = alltrue(flatten([for members in values(var.users) : [for member in members : can(regex("^serviceAccount:service-[0-9]+@[a-z-]+[.]iam[.]gserviceaccount[.]com$", member))]]))
    error_message = "Only Google's own service accounts may use a key."
  }
}
