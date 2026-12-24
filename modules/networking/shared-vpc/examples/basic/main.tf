module "shared_vpc" {
  source = "../.."

  host_project_id = "customer-a-netp-x1"
  subnet_regions  = { app = "asia-south1" }
  service_projects = {
    shop = { project_id = "customer-a-shop-x1", project_number = "123456789012", subnets = ["app"] }
  }
}
