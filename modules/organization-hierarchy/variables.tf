variable "organization_id" {
  description = "Numeric ID of the existing organization."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+$", var.organization_id))
    error_message = "Must be numeric."
  }
}

variable "folders" {
  description = "Folders by permanent key. parent is the key of a top-level folder, or null for the organization. Changing a key or moving a folder between levels would replace it."
  type = map(object({
    display_name = string
    parent       = optional(string)
  }))

  validation {
    condition     = alltrue([for folder in values(var.folders) : can(regex("^[A-Za-z0-9][A-Za-z0-9 _-]{1,28}[A-Za-z0-9]$", folder.display_name))])
    error_message = "Display names must be 3 to 30 letters, digits, spaces, hyphens or underscores, starting and ending with a letter or digit."
  }

  validation {
    condition = alltrue([
      for folder in values(var.folders) :
      folder.parent == null ? true : contains([for key, top in var.folders : key if top.parent == null], folder.parent)
    ])
    error_message = "A parent must be the key of a top-level folder in the same map."
  }

  validation {
    condition = length(var.folders) == length(distinct([
      for folder in values(var.folders) : lower("${coalesce(folder.parent, "organization")}/${folder.display_name}")
    ]))
    error_message = "Folders with the same parent must have different names."
  }
}
