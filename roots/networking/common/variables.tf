variable "environment" {
  description = "Which network to build."
  type        = string

  validation {
    condition     = contains(["prod", "nonprod"], var.environment)
    error_message = "Must be prod or nonprod."
  }
}

variable "customer" {
  description = "Validated customer configuration from foundationctl. Only the parts this root uses are declared."
  type = object({
    metadata = object({ customer_id = string })
    spec = object({
      regions = object({ primary = string })
      gke     = object({ enabled = bool, environments = list(string) })
      projects = object({
        cost_center = string
        owner       = string
        additional  = map(object({ environment = string, subnets = list(string) }))
      })
      network = object({
        connected_external_cidrs = list(string)
        flow_log_sampling        = number
        nat_enabled              = bool
        egress_domains           = optional(list(string), [])
        environments = map(object({
          cidrs = list(string)
          subnets = map(object({
            region           = string
            range            = string
            secondary_ranges = map(string)
          }))
          firewall_rules = map(object({
            description             = string
            direction               = string
            priority                = number
            from                    = list(string)
            to                      = list(string)
            protocol                = string
            ports                   = list(string)
            target_service_accounts = optional(list(string), [])
          }))
        }))
      })
    })
  })
}

variable "interfaces" {
  description = "Published outputs of earlier roots."
  type = object({
    projects = object({ project_ids = map(string), project_numbers = map(string) })
  })
}
