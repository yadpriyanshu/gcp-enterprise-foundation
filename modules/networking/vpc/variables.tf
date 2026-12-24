variable "project_id" {
  description = "Project that holds the network."
  type        = string
}

variable "name" {
  description = "Network name. It cannot be changed later."
  type        = string
}

variable "description" {
  description = "What the network is for."
  type        = string
}

variable "subnets" {
  description = "Subnets by name. Names, regions and ranges are permanent."
  type = map(object({
    region           = string
    range            = string
    secondary_ranges = optional(map(string), {})
  }))

  validation {
    condition     = alltrue([for subnet in values(var.subnets) : can(cidrnetmask(subnet.range))])
    error_message = "Each range must be an IPv4 network such as 10.0.0.0/20."
  }
}

variable "flow_log_sampling" {
  description = "Share of traffic recorded in flow logs. It drives their cost."
  type        = number

  validation {
    condition     = var.flow_log_sampling > 0 && var.flow_log_sampling <= 1
    error_message = "Must be above 0 and at most 1. Flow logs cannot be switched off."
  }
}

variable "google_api_ranges" {
  description = "Addresses of Google APIs that are reached privately."
  type        = set(string)
}

variable "internet_route" {
  description = "Whether there is a way out to the internet. Without it, NAT does nothing."
  type        = bool
}
