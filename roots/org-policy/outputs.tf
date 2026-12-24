output "enforced_constraints" {
  description = "Constraints enforced for the whole organization, published for later roots."
  value       = module.organization_policies.enforced_constraints
}

output "exceptions" {
  description = "Constraints lifted, by project or folder."
  value       = module.organization_policies.exceptions
}
