variable "organization_id" {
  description = "Organization whose logs are collected."
  type        = string
}

variable "project_id" {
  description = "Project that stores the logs."
  type        = string
}

variable "location" {
  description = "Region of the log bucket. It cannot be changed later."
  type        = string
}

variable "name" {
  description = "Name of the bucket and the sink. It cannot be changed later."
  type        = string
}

variable "description" {
  description = "What the logs are for."
  type        = string
}

variable "filter" {
  description = "Which log entries to collect."
  type        = string

  validation {
    condition     = trimspace(var.filter) != ""
    error_message = "An empty filter would copy every log and could be expensive."
  }
}

variable "retention_days" {
  description = "How long entries are kept."
  type        = number

  validation {
    condition     = var.retention_days >= 365 && var.retention_days <= 3650
    error_message = "Audit logs are kept for 365 to 3650 days, as the policy check requires."
  }
}

variable "locked" {
  description = "Locks the retention period. This can never be undone, by anyone. Use false only in test organizations."
  type        = bool
  default     = true
}

variable "writer_identity" {
  description = "Member that already has write access to the project's log buckets."
  type        = string
}
