variable "host_project_id" {
  description = "Project that holds the shared network."
  type        = string
}

variable "subnet_regions" {
  description = "Region of each shared subnet, by subnet name."
  type        = map(string)
}

variable "service_projects" {
  description = "Projects that use the network, and the subnets each may use. Set clusters for a project that runs GKE."
  type = map(object({
    project_id     = string
    project_number = string
    subnets        = set(string)
    clusters       = optional(bool, false)
  }))
  default = {}

  validation {
    condition     = alltrue([for project in values(var.service_projects) : length(project.subnets) > 0])
    error_message = "A project must be given at least one subnet."
  }
}
