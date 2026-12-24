variable "customer" {
  description = "Validated customer configuration from foundationctl. Only the parts this root uses are declared."
  type = object({
    metadata = object({ customer_id = string })
    spec = object({
      projects = object({ cost_center = string, owner = string })
      network = object({
        connected_external_cidrs = list(string)
        environments             = map(object({ cidrs = list(string) }))
      })
      gke = object({
        location           = string
        release_channel    = string
        admin_access       = string
        maintenance_window = object({ days = list(string), start_time = string, hours = number })
        node_pools = map(object({
          machine_type = string
          min_nodes    = number
          max_nodes    = number
          disk_size_gb = number
        }))
      })
    })
  })
}

# A root name with a slash cannot appear in a type, so ../common checks the parts it uses.
variable "interfaces" {
  description = "Published outputs of earlier roots."
  type        = any
}
