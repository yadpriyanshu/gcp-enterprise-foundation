variable "customer" {
  description = "Validated customer configuration from foundationctl. Only the parts this root uses are declared."
  type = object({
    spec = object({
      access       = object({ groups = map(string) })
      gke          = object({ enabled = bool, environments = list(string) })
      organization = object({ organization_id = string })
    })
  })
}

variable "interfaces" {
  description = "Published outputs of earlier roots."
  type = object({
    hierarchy = object({ folder_ids = map(string) })
    projects  = object({ project_ids = map(string), project_numbers = map(string) })
  })
}

variable "identity_project_id" {
  description = "Project that holds the deployment accounts, from pipeline.yaml."
  type        = string
}
