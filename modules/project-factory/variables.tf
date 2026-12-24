variable "billing_account_id" {
  description = "The customer's billing account, linked to every project."
  type        = string

  validation {
    condition     = can(regex("^[A-Z0-9]{6}-[A-Z0-9]{6}-[A-Z0-9]{6}$", var.billing_account_id))
    error_message = "Must look like AAAAAA-BBBBBB-CCCCCC."
  }
}

variable "projects" {
  description = "Projects by permanent key. Critical projects also get a lien against deletion."
  type = map(object({
    project_id = string
    name       = string
    folder_id  = string
    apis       = optional(set(string), [])
    labels     = map(string)
    critical   = optional(bool, false)
  }))

  validation {
    condition     = alltrue([for project in values(var.projects) : can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", project.project_id))])
    error_message = "A project ID must be 6 to 30 lowercase letters, digits or hyphens, starting with a letter and not ending with a hyphen."
  }

  validation {
    condition     = alltrue([for project in values(var.projects) : can(regex("^[A-Za-z0-9' !-]{3,29}[A-Za-z0-9]$", project.name))])
    error_message = "A project name must be 4 to 30 letters, digits, spaces, hyphens, quotes or exclamation marks, ending with a letter or digit."
  }

  validation {
    condition     = alltrue([for project in values(var.projects) : can(regex("^[0-9]+$", project.folder_id))])
    error_message = "Every project must sit in a folder, given by its numeric ID."
  }
}
