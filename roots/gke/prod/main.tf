module "gke" {
  source = "../common"

  environment = "prod"
  customer    = var.customer
  interfaces  = var.interfaces
  network     = var.interfaces["networking/prod"]
}
