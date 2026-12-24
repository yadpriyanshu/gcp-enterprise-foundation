variable "environment" {
  description = "Which cluster to build."
  type        = string

  validation {
    condition     = contains(["prod", "nonprod"], var.environment)
    error_message = "Must be prod or nonprod."
  }
}

variable "network" {
  description = "Published outputs of the network root for the same environment."
  type = object({
    network_id = string
    subnets    = map(object({ id = string }))
  })
}

variable "customer" {
  description = "Validated customer configuration from foundationctl. Only the parts this root uses are declared."
  type = object({
    metadata = object({ customer_id = string })
    spec = object({
      projects = object({ cost_center = string, owner = string })
      network = object({
        connected_external_cidrs = list(string)
        environments             = map(object({ cidrs = list(string) }))
      })
      gke = object({
        location           = string
        release_channel    = string
        admin_access       = string
        maintenance_window = object({ days = list(string), start_time = string, hours = number })
        node_pools = map(object({
          machine_type = string
          min_nodes    = number
          max_nodes    = number
          disk_size_gb = number
        }))
      })
    })
  })
}

variable "interfaces" {
  description = "Published outputs of earlier roots."
  type = object({
    projects  = object({ project_ids = map(string) })
    audit-kms = object({ key_ids = map(string) })
    security  = object({ protected_cluster_projects = list(string) })
  })

  # Without its image rules a project accepts every image, and nothing would look wrong.
  validation {
    condition     = contains(var.interfaces.security.protected_cluster_projects, var.interfaces.projects.project_ids[{ prod = "gkep", nonprod = "gken" }[var.environment]])
    error_message = "Deploy the security root again first. It has not set the image rules for this cluster's project."
  }
}
