# Test root. It has no resources, so it can be applied without GCP.
terraform {
  required_version = "~> 1.17.3"
  backend "gcs" {}
}

variable "customer" {
  type = any
}

variable "interfaces" {
  type = any
}

output "customer_id" {
  value = var.customer.metadata.customer_id
}

output "regions" {
  value = var.customer.spec.regions.allowed
}

output "earlier_roots" {
  value = keys(var.interfaces)
}
