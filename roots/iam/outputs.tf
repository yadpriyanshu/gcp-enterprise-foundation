output "deployers" {
  description = "Deployment functions that now have access, published for later roots."
  value       = sort(distinct([for item in local.deployers : item.function]))

  depends_on = [module.grants]
}
