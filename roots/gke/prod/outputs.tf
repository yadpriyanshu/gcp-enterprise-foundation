output "cluster_id" {
  description = "Full cluster name."
  value       = module.gke.cluster_id
}

output "workload_pool" {
  description = "Identity pool for workloads."
  value       = module.gke.workload_pool
}
