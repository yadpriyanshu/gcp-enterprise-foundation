output "budget_id" {
  description = "Full name of the monthly budget."
  value       = module.budget.budget_id
}

output "billing_dataset_id" {
  description = "Dataset that receives the cost data."
  value       = module.billing_export.dataset_id
}
