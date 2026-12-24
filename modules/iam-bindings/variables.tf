variable "grants" {
  description = "Grants by unique key. Each gives one member one role on one folder or project."
  type = map(object({
    scope  = string
    role   = string
    member = string
  }))

  validation {
    condition     = alltrue([for grant in values(var.grants) : can(regex("^(folders/[0-9]+|projects/[a-z][a-z0-9-]{4,28}[a-z0-9])$", grant.scope))])
    error_message = "A scope must be folders/<number> or projects/<id>."
  }

  validation {
    condition     = alltrue([for grant in values(var.grants) : can(regex("^(serviceAccount|group):[^@ ]+@[^@ ]+$", grant.member))])
    error_message = "A member must be a service account or a group. Single people and public members are not allowed."
  }

  validation {
    condition = alltrue([
      for grant in values(var.grants) :
      startswith(grant.role, "roles/") && !contains(["roles/owner", "roles/editor", "roles/viewer"], grant.role)
    ])
    error_message = "Basic roles are not allowed."
  }

  validation {
    condition     = length(distinct(values(var.grants))) == length(var.grants)
    error_message = "Two keys describe the same grant. Removing one would remove the access of both."
  }
}
