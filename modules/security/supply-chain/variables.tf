variable "project_id" {
  description = "Project that holds the repositories."
  type        = string
}

variable "location" {
  description = "Region of the repositories. It cannot be changed later."
  type        = string
}

variable "repositories" {
  description = "Container image repositories by name, with the service accounts that may pull and push."
  type = map(object({
    readers = optional(set(string), [])
    writers = optional(set(string), [])
  }))
  default = {}

  validation {
    condition = alltrue(flatten([
      for repository in values(var.repositories) : [for member in setunion(repository.readers, repository.writers) : startswith(member, "serviceAccount:")]
    ]))
    error_message = "Only service accounts may pull or push."
  }
}

variable "vulnerability_scanning" {
  description = "Whether pushed images are scanned. Google charges for each new image."
  type        = bool
}

variable "labels" {
  description = "Labels for every repository."
  type        = map(string)
}

variable "cluster_projects" {
  description = "Projects with clusters, by key. Their clusters run only images from the repositories above and from allowed_images."
  type        = map(string)
  default     = {}
}

variable "allowed_images" {
  description = "More image sources for clusters, as Binary Authorization patterns."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for pattern in var.allowed_images : can(regex("^[a-z0-9.-]+[.][a-z]+(:[0-9]+)?/([A-Za-z0-9._-]+/)*[A-Za-z0-9._-]+(/[*]{1,2}|[@:][A-Za-z0-9._:-]+)?$", pattern))])
    error_message = "A pattern must name a registry and at least one whole path segment, with a wildcard only as the last segment."
  }
}
