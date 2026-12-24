variable "project_id" {
  description = "Project that holds the cluster."
  type        = string
}

variable "location" {
  description = "Region of the cluster."
  type        = string
}

variable "cluster_name" {
  description = "Name of the cluster."
  type        = string
}

variable "name" {
  description = "Start of the pool's name. Google adds a unique ending, so a replacement can run beside the old pool."
  type        = string

  validation {
    # Google allows 40 characters, and the ending takes 27 of them.
    condition     = can(regex("^[a-z]([-a-z0-9]{0,10}[a-z0-9])?$", var.name))
    error_message = "Pool names are 1 to 12 lowercase letters, digits or hyphens."
  }
}

variable "machine_type" {
  description = "Machine type of every node."
  type        = string
}

variable "min_nodes" {
  description = "Fewest nodes in the whole pool."
  type        = number

  validation {
    condition     = var.min_nodes >= 0 && floor(var.min_nodes) == var.min_nodes
    error_message = "Must be a whole number, 0 or more."
  }
}

variable "max_nodes" {
  description = "Most nodes in the whole pool."
  type        = number

  validation {
    condition     = var.max_nodes >= max(var.min_nodes, 3)
    error_message = "Must be at least 3, because each zone starts with one node, and not below min_nodes."
  }
}

variable "disk_size_gb" {
  description = "Boot disk size of each node."
  type        = number
  default     = 100

  validation {
    condition     = var.disk_size_gb >= 50 && var.disk_size_gb <= 2000
    error_message = "Must be 50 to 2000 GB."
  }
}

variable "service_account" {
  description = "Email of the service account for nodes."
  type        = string

  validation {
    condition     = !endswith(var.service_account, "@developer.gserviceaccount.com")
    error_message = "The default service account is not allowed."
  }
}

variable "labels" {
  description = "Labels for the machines and disks."
  type        = map(string)
}
