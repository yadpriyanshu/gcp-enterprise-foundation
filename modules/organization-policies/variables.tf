variable "organization_id" {
  description = "Numeric ID of the existing organization."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+$", var.organization_id))
    error_message = "Must be numeric."
  }
}

variable "policies" {
  description = "Organization-wide policies by constraint name. Each sets exactly one of enforce, deny_all or allowed_values."
  type = map(object({
    enforce        = optional(bool, false)
    deny_all       = optional(bool, false)
    allowed_values = optional(list(string), [])
  }))

  validation {
    condition = alltrue([
      for policy in values(var.policies) :
      length([for used in [policy.enforce, policy.deny_all, length(policy.allowed_values) > 0] : used if used]) == 1
    ])
    error_message = "Each policy must set exactly one of enforce, deny_all or allowed_values. An empty list would allow everything."
  }
}

variable "exceptions" {
  description = "Approved exceptions by unique key. Each lifts one constraint for one project or folder."
  type = map(object({
    constraint     = string
    scope          = string
    allowed_values = optional(list(string), [])
  }))
  default = {}

  validation {
    condition = alltrue([
      for item in values(var.exceptions) :
      try(var.policies[item.constraint].enforce, false) ? length(item.allowed_values) == 0 : length(item.allowed_values) > 0
    ])
    error_message = "An exception to a list constraint must name the values it adds, so it can never allow everything. An exception to a boolean constraint takes no values."
  }

  validation {
    condition     = alltrue(flatten([for item in values(var.exceptions) : [for value in item.allowed_values : can(regex("^[A-Za-z0-9:@._/-]+$", value)) && !contains(["all", "*"], lower(value))]]))
    error_message = "Exception values must be single, explicit values."
  }

  validation {
    condition     = alltrue([for item in values(var.exceptions) : can(regex("^(projects/[a-z][a-z0-9-]{4,28}[a-z0-9]|folders/[0-9]+)$", item.scope))])
    error_message = "An exception must name one project or folder, never the organization."
  }

  validation {
    condition     = alltrue([for item in values(var.exceptions) : contains(keys(var.policies), item.constraint)])
    error_message = "An exception must refer to a constraint in policies."
  }
}
