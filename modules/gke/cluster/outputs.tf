output "name" {
  description = "Cluster name."
  value       = google_container_cluster.this.name
}

output "cluster_id" {
  description = "Full cluster name."
  value       = google_container_cluster.this.id
}

output "workload_pool" {
  description = "Identity pool for workloads."
  value       = google_container_cluster.this.workload_identity_config[0].workload_pool
}
