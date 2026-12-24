variable "project_id" {
  description = "Project that holds the network."
  type        = string
}

variable "name" {
  description = "Name of the DNS policy."
  type        = string
}

variable "network_id" {
  description = "Network whose lookups are answered and recorded."
  type        = string
}

variable "google_api_domains" {
  description = "Google domains to answer privately, each with the name that holds the addresses."
  type        = map(string)
}

variable "google_api_addresses" {
  description = "Private addresses of Google APIs."
  type        = list(string)
}

variable "labels" {
  description = "Labels for every zone."
  type        = map(string)
}
