variable "project_id" {
  description = "Project that holds the cluster."
  type        = string
}

variable "name" {
  description = "Cluster name. It cannot be changed later."
  type        = string

  validation {
    condition     = can(regex("^[a-z]([-a-z0-9]{0,38}[a-z0-9])?$", var.name))
    error_message = "Cluster names are 1 to 40 lowercase letters, digits or hyphens."
  }
}

variable "location" {
  description = "Region of the cluster. It cannot be changed later."
  type        = string

  validation {
    condition     = can(regex("^[a-z]+-[a-z]+[0-9]+$", var.location))
    error_message = "Must be a region such as asia-south1. A single zone would be one point of failure."
  }
}

variable "network_id" {
  description = "Full name of the network, usually in another project."
  type        = string
}

variable "subnet_id" {
  description = "Full name of the subnet for nodes."
  type        = string
}

variable "pods_range_name" {
  description = "Secondary range of the subnet for pods."
  type        = string
}

variable "services_range_name" {
  description = "Secondary range of the subnet for services."
  type        = string
}

variable "admin_access" {
  description = "How administrators reach the control plane: private (an internal address) or dns (Google's DNS name, guarded by IAM)."
  type        = string
  default     = "private"

  validation {
    condition     = contains(["private", "dns"], var.admin_access)
    error_message = "Must be private or dns."
  }
}

variable "admin_ranges" {
  description = "Internal ranges that may reach the private address. Unused with dns."
  type        = set(string)
  default     = []

  validation {
    condition     = alltrue([for range in var.admin_ranges : can(regex("^(10\\.|172\\.(1[6-9]|2[0-9]|3[01])\\.|192\\.168\\.|100\\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\\.)", range))])
    error_message = "Only private ranges are allowed."
  }
}

variable "secrets_key_id" {
  description = "Key that encrypts Kubernetes secrets, in the same region. The GKE service agent must be able to use it."
  type        = string

  validation {
    condition     = can(regex("^projects/[^/]+/locations/[^/]+/keyRings/[^/]+/cryptoKeys/[^/]+$", var.secrets_key_id)) && strcontains(var.secrets_key_id, "/locations/${var.location}/")
    error_message = "Must be the full name of a key in the cluster's region."
  }
}

variable "node_service_account" {
  description = "Email of the service account for nodes."
  type        = string

  validation {
    condition     = !endswith(var.node_service_account, "@developer.gserviceaccount.com")
    error_message = "The default service account is not allowed."
  }
}

variable "release_channel" {
  description = "How early new Kubernetes versions arrive."
  type        = string

  validation {
    condition     = contains(["RAPID", "REGULAR", "STABLE", "EXTENDED"], var.release_channel)
    error_message = "Must be RAPID, REGULAR, STABLE or EXTENDED."
  }
}

variable "maintenance_window" {
  description = "When Google may upgrade the cluster, in UTC."
  type = object({
    days       = list(string)
    start_time = string
    hours      = number
  })
}

variable "labels" {
  description = "Labels for the cluster."
  type        = map(string)
}
