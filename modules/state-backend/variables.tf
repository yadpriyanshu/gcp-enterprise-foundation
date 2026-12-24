variable "project_id" {
  description = "State project. Bucket names start with this ID because they are globally unique."
  type        = string
}

variable "location" {
  description = "Primary region for all buckets."
  type        = string

  validation {
    condition     = can(regex("^[a-z]+-[a-z]+[0-9]+$", var.location))
    error_message = "Must be a region, such as asia-south1."
  }
}

variable "secondary_location" {
  description = "Second region in the same multi-region. Every bucket then keeps a copy in both, so state survives the loss of one region. Leave empty only for tests."
  type        = string
  default     = null

  validation {
    condition = var.secondary_location == null || (
      can(regex("^[a-z]+-[a-z]+[0-9]+$", var.secondary_location)) &&
      contains(["asia", "europe", "us"], split("-", var.location)[0]) &&
      try(split("-", var.secondary_location)[0] == split("-", var.location)[0], false) &&
      var.secondary_location != var.location
    )
    error_message = "Must be a different region on the same continent (asia, europe or us), so that both stay in one multi-region."
  }
}

variable "turbo_replication" {
  description = "Copies new objects to the second region within 15 minutes, instead of within 12 hours."
  type        = bool
  default     = true
}

variable "noncurrent_version_days" {
  description = "Days an old version of state or an interface file is kept. The newest 50 are always kept."
  type        = number
  default     = 365

  validation {
    condition     = var.noncurrent_version_days >= 30
    error_message = "Keep old versions for at least 30 days."
  }
}

variable "lock_record_retention" {
  description = "Locks the retention of deployment records, so that nobody can shorten it. Cannot be undone."
  type        = bool
  default     = false
}

variable "interface_readers" {
  description = "Members that read every interface file, keyed by a fixed name such as 'networking plan'."
  type        = map(string)

  validation {
    condition     = alltrue([for member in values(var.interface_readers) : startswith(member, "serviceAccount:")])
    error_message = "Only service accounts may read interface files."
  }
}

variable "labels" {
  description = "Labels for all buckets."
  type        = map(string)

  validation {
    condition     = alltrue([for key in ["customer_id", "environment", "application", "cost_center", "owner"] : try(var.labels[key], "") != ""])
    error_message = "Labels must include customer_id, environment, application, cost_center and owner."
  }
}

variable "roots" {
  description = "Terraform roots and the IAM members that plan and apply each one."
  type = map(object({
    plan_member  = string
    apply_member = string
  }))

  validation {
    condition     = alltrue([for name in keys(var.roots) : can(regex("^[a-z][a-z0-9-]*(/[a-z0-9-]+)?$", name)) && !contains(["bootstrap", "scans"], split("/", name)[0])])
    error_message = "Root names use lowercase letters, digits and hyphens with at most one slash. The bootstrap root is never available to pipelines, and scans is the folder of the scan records."
  }

  validation {
    condition     = alltrue([for root in values(var.roots) : root.plan_member != root.apply_member])
    error_message = "Plan and apply must use different identities."
  }

  validation {
    condition = alltrue(flatten([
      for root in values(var.roots) : [for member in [root.plan_member, root.apply_member] : startswith(member, "serviceAccount:")]
    ]))
    error_message = "Only service accounts can be given access to state."
  }
}

variable "verifier" {
  description = "Service account that scans the foundation. It reads interfaces and records, and adds scan records."
  type        = string
}

variable "kms_key_id" {
  description = "Optional customer-managed key. It must be in the bootstrap folder, and the Cloud Storage service agent must already be able to use it."
  type        = string
  default     = null
}

variable "plan_retention_days" {
  description = "Days before saved plans are deleted. They hold sensitive values in cleartext and can be applied for 24 hours only."
  type        = number
  default     = 1

  validation {
    condition     = var.plan_retention_days >= 1 && var.plan_retention_days <= 30
    error_message = "Must be between 1 and 30 days."
  }
}

variable "record_retention_days" {
  description = "Days during which deployment records cannot be changed or deleted."
  type        = number
  default     = 365

  validation {
    condition     = var.record_retention_days >= 30
    error_message = "Must be at least 30 days."
  }
}
