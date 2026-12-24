output "enforced_constraints" {
  description = "Constraints set for the whole organization."
  value       = sort(keys(google_org_policy_policy.baseline))
}

output "exceptions" {
  description = "Constraints lifted, by project or folder."
  value       = { for key, policy in google_org_policy_policy.exception : key => policy.parent }
}
