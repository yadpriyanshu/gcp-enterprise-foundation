output "cluster_id" {
  description = "Full cluster name."
  value       = module.cluster.cluster_id
}

output "workload_pool" {
  description = "Identity pool for workloads."
  value       = module.cluster.workload_pool
}
