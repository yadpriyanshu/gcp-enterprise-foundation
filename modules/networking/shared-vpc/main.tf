resource "google_compute_shared_vpc_host_project" "this" {
  project         = var.host_project_id
  deletion_policy = "PREVENT"

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_compute_shared_vpc_service_project" "this" {
  for_each = var.service_projects

  host_project    = google_compute_shared_vpc_host_project.this.project
  service_project = each.value.project_id
}

locals {
  # Each project may use only the subnets listed for it, never the whole host project.
  subnet_users = merge(flatten([
    for key, project in var.service_projects : [
      for subnet in project.subnets : merge(
        { "${key} ${subnet}" = {
          subnet = subnet
          member = "serviceAccount:${project.project_number}@cloudservices.gserviceaccount.com"
        } },
        project.clusters ? { "${key} ${subnet} clusters" = {
          subnet = subnet
          member = "serviceAccount:service-${project.project_number}@container-engine-robot.iam.gserviceaccount.com"
        } } : {},
      )
    ]
  ])...)
}

# Google uses these accounts to create machines and clusters for the project.
resource "google_compute_subnetwork_iam_member" "this" {
  for_each = local.subnet_users

  project    = var.host_project_id
  region     = var.subnet_regions[each.value.subnet]
  subnetwork = each.value.subnet
  role       = "roles/compute.networkUser"
  member     = each.value.member

  depends_on = [google_compute_shared_vpc_service_project.this]
}
