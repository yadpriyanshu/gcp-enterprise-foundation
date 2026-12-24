variable "customer_id" {
  description = "Customer identifier from the customer configuration."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,18}[a-z0-9]$", var.customer_id))
    error_message = "Must be 3 to 20 lowercase letters, digits or hyphens, starting with a letter."
  }
}

variable "organization_id" {
  description = "Numeric ID of the customer's existing organization."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+$", var.organization_id))
    error_message = "Must be numeric."
  }
}

variable "billing_account_id" {
  description = "Billing account for the two bootstrap projects."
  type        = string
}

variable "region" {
  description = "Primary region for the state buckets, and default location of new log buckets in the organization."
  type        = string
}

variable "secondary_region" {
  description = "Second region on the same continent. State is kept in both, so losing one region loses nothing."
  type        = string

  validation {
    condition     = split("-", var.secondary_region)[0] == split("-", var.region)[0] && var.secondary_region != var.region
    error_message = "Must be a different region on the same continent as region, so that state stays in one jurisdiction."
  }
}

variable "lock_retention" {
  description = "Locks the retention of deployment records so that nobody, administrators included, can shorten it. Cannot be undone. Use true for production and false only in test organizations."
  type        = bool
}

variable "project_suffix" {
  description = "Short suffix that makes project IDs globally unique."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]{2,4}$", var.project_suffix))
    error_message = "Must be 2 to 4 lowercase letters or digits."
  }
}

variable "cost_center" {
  description = "Cost center label."
  type        = string
}

variable "owner" {
  description = "Owning team label. Not an email address."
  type        = string
}

variable "github_repository_id" {
  description = "Numeric ID of this customer's repository."
  type        = string
}

variable "github_owner_id" {
  description = "Numeric ID of the platform GitHub organization."
  type        = string
}

variable "framework_repository" {
  description = "The framework repository as owner/name."
  type        = string
}

variable "framework_refs" {
  description = "Framework releases whose reusable workflows may deploy: full commit SHAs or protected refs/tags/vX.Y.Z tags. Add the next release before upgrading and remove the old one afterwards."
  type        = list(string)
}
