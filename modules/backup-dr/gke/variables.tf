variable "cluster_id" {
  description = "Full name of the cluster to back up."
  type        = string

  validation {
    condition     = can(regex("^projects/[^/]+/locations/[a-z]+-[a-z]+[0-9]+/clusters/[^/]+$", var.cluster_id))
    error_message = "Must be the full name of a regional cluster."
  }
}

variable "project_id" {
  description = "Project that holds the backups. It must not be the cluster's own."
  type        = string

  validation {
    condition     = var.project_id != split("/", var.cluster_id)[1]
    error_message = "Backups must be kept in another project than the cluster."
  }
}

variable "project_number" {
  description = "Number of the backup project."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{6,20}$", var.project_number))
    error_message = "Must be the project number, not its ID."
  }
}

variable "cluster_project_number" {
  description = "Number of the cluster's project, the only place a backup may be restored to."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{6,20}$", var.cluster_project_number))
    error_message = "Must be the project number, not its ID."
  }
}

variable "lock_retention" {
  description = "Locks retention and the deletion lock. This can never be undone, by anyone."
  type        = bool
  default     = false
}

variable "name" {
  description = "Name of the backup plan. It cannot be changed later."
  type        = string
}

variable "location" {
  description = "Region that holds the backups. It cannot be changed later."
  type        = string
}

variable "key_id" {
  description = "Encryption key for the backups, in the same region as they are."
  type        = string

  validation {
    condition     = strcontains(var.key_id, "/locations/${var.location}/")
    error_message = "The key must be in the region of the backups."
  }
}

variable "target_rpo_minutes" {
  description = "How much work may be lost, in minutes. Google schedules backups to meet it."
  type        = number

  validation {
    condition     = var.target_rpo_minutes >= 60 && var.target_rpo_minutes <= 1440
    error_message = "Must be between one hour and one day."
  }
}

variable "retention_days" {
  description = "Age at which a backup is deleted automatically."
  type        = number

  validation {
    condition     = var.retention_days >= 7 && var.retention_days * 1440 <= 360 * var.target_rpo_minutes
    error_message = "Must be 7 days or more, and at most 360 times the target."
  }
}

variable "delete_lock_days" {
  description = "Age before which nobody can delete a backup."
  type        = number

  validation {
    condition     = var.delete_lock_days >= 0 && var.delete_lock_days <= min(90, var.retention_days)
    error_message = "Must be at most 90 days, and no longer than the retention."
  }
}

variable "labels" {
  description = "Labels for the plan and channels."
  type        = map(string)
}
