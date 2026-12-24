variable "project_id" {
  description = "Identity project that holds the pool."
  type        = string
}

variable "project_number" {
  description = "Number of the same project. Principal identifiers use the number, not the ID."
  type        = string
}

variable "pool_id" {
  description = "Workload identity pool ID."
  type        = string
  default     = "github"
}

variable "github_repository_id" {
  description = "Numeric ID of the customer's repository. Names can be re-registered; IDs cannot."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+$", var.github_repository_id))
    error_message = "Use the numeric repository ID, not its name."
  }
}

variable "github_owner_id" {
  description = "Numeric ID of the GitHub organization that owns the repository."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+$", var.github_owner_id))
    error_message = "Use the numeric owner ID, not its name."
  }
}

variable "branch" {
  description = "The only branch whose jobs may authenticate."
  type        = string
  default     = "main"

  validation {
    condition     = can(regex("^[A-Za-z0-9._/-]+$", var.branch))
    error_message = "The branch name contains characters that are not allowed."
  }
}

variable "framework_repository" {
  description = "The framework repository, as owner/name, that holds the reusable workflows."
  type        = string

  validation {
    condition     = can(regex("^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$", var.framework_repository))
    error_message = "Must be owner/repository."
  }
}

variable "workflows" {
  description = "File names of the reusable workflows that may authenticate."
  type        = set(string)
  default = [
    "reusable-scan.yml",
    "reusable-terraform-apply.yml",
    "reusable-terraform-plan.yml",
    "reusable-verify.yml",
  ]

  validation {
    condition     = length(var.workflows) > 0 && alltrue([for file in var.workflows : can(regex("^[A-Za-z0-9._-]+\\.ya?ml$", file))])
    error_message = "List workflow file names only, such as reusable-terraform-plan.yml."
  }
}

variable "framework_refs" {
  description = "Framework releases the customer approved: full commit SHAs, or tags such as refs/tags/v1.4.0 that a ruleset protects. Branches are never accepted."
  type        = list(string)

  validation {
    condition     = length(var.framework_refs) > 0 && length(var.framework_refs) <= 4
    error_message = "List 1 to 4 releases: the current one and, during an upgrade, the next."
  }

  validation {
    condition     = alltrue([for ref in var.framework_refs : can(regex("^([0-9a-f]{40}|refs/tags/v[0-9]+\\.[0-9]+\\.[0-9]+)$", ref))])
    error_message = "Each release must be a full 40-character commit SHA or refs/tags/vMAJOR.MINOR.PATCH."
  }
}

variable "environments" {
  description = "GitHub environments whose jobs may authenticate."
  type        = set(string)

  validation {
    condition     = length(var.environments) > 0 && alltrue([for name in var.environments : can(regex("^[a-z][a-z0-9-]*$", name))])
    error_message = "List at least one environment, using lowercase letters, digits and hyphens."
  }
}
