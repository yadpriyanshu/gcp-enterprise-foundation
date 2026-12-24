variable "project_id" {
  description = "Project that holds the network."
  type        = string
}

variable "name" {
  description = "Name of the firewall policy."
  type        = string
}

variable "network_id" {
  description = "Network the policy applies to."
  type        = string
}

variable "internal_ranges" {
  description = "The customer's own and connected ranges, which machines may open connections to."
  type        = list(string)
}

variable "google_api_ranges" {
  description = "Addresses of Google APIs that are reached privately."
  type        = list(string)
}

variable "internet_https" {
  description = "Whether machines may open HTTPS connections to the internet."
  type        = bool
}

variable "internet_https_domains" {
  description = "If set, HTTPS to the internet reaches only these domain names instead of every address."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for name in var.internet_https_domains : can(regex("^([a-z0-9-]+\\.)+[a-z]{2,}$", name))])
    error_message = "Each entry must be a full domain name, such as pypi.org. Wildcards are not supported."
  }
}

variable "cluster_ranges" {
  description = "Node, pod and service ranges of GKE clusters on this network. Empty if there is no cluster."
  type        = list(string)
  default     = []
}

variable "rules" {
  description = "Extra traffic to allow, by name."
  type = map(object({
    description             = string
    direction               = string
    priority                = number
    from                    = list(string)
    to                      = list(string)
    protocol                = string
    ports                   = list(string)
    target_service_accounts = optional(list(string), [])
  }))
  default = {}

  validation {
    condition     = alltrue([for rule in values(var.rules) : rule.priority >= 1000 && rule.priority <= 1999])
    error_message = "Priorities must be 1000 to 1999."
  }

  validation {
    condition     = length(distinct([for rule in values(var.rules) : rule.priority])) == length(var.rules)
    error_message = "Each rule needs its own priority."
  }

  validation {
    condition     = alltrue([for rule in values(var.rules) : contains(["ingress", "egress"], rule.direction) && length(rule.description) >= 10])
    error_message = "Each rule needs a direction of ingress or egress, and a description."
  }

  validation {
    condition = alltrue(flatten([
      for rule in values(var.rules) : [for cidr in concat(rule.from, rule.direction == "egress" ? [] : rule.to) : tonumber(split("/", cidr)[1]) >= 8]
    ]))
    error_message = "Sources and internal destinations must be /8 or smaller."
  }

  validation {
    condition     = alltrue([for rule in values(var.rules) : length(rule.from) > 0 && length(rule.to) > 0])
    error_message = "Each rule must say where traffic comes from and where it goes."
  }

  validation {
    # A wide destination is allowed only for named TCP or UDP ports, so no rule opens every
    # port, or every protocol, to the internet.
    condition = alltrue(flatten([for rule in values(var.rules) : [
      for cidr in rule.to :
      rule.direction != "egress" || tonumber(split("/", cidr)[1]) >= 8 || (
        contains(["tcp", "udp"], rule.protocol) && length(rule.ports) > 0 &&
        length(setintersection(rule.ports, ["0-65535", "1-65535"])) == 0
      )
    ]]))
    error_message = "Egress to a range wider than /8 must name TCP or UDP ports, and not every port."
  }

  validation {
    condition = alltrue(flatten([for rule in values(var.rules) : [
      for account in rule.target_service_accounts : can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]@[a-z][a-z0-9-]{4,28}[a-z0-9]\\.iam\\.gserviceaccount\\.com$", account))
    ]]))
    error_message = "Targets must be service account email addresses of a project."
  }
}
