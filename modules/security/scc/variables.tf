variable "organization_id" {
  description = "Organization whose findings are published. Security Command Center must already be active."
  type        = string
}

variable "project_id" {
  description = "Project that receives the findings."
  type        = string
}

variable "name" {
  description = "Name of the topic and the notification. It cannot be changed later."
  type        = string
}

variable "regions" {
  description = "Regions that may store findings while they wait to be read."
  type        = list(string)

  validation {
    condition     = length(var.regions) > 0
    error_message = "At least one region is required."
  }
}

variable "labels" {
  description = "Labels for the topic."
  type        = map(string)
}
