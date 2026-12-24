variable "project_id" {
  description = "Project that holds the network."
  type        = string
}

variable "network_id" {
  description = "Network whose machines need outbound internet."
  type        = string
}

variable "regions" {
  description = "Regions with subnets that need it. Each has its own cost."
  type        = set(string)
}
