module "network" {
  source = "../common"

  environment = "prod"
  customer    = var.customer
  interfaces  = var.interfaces
}
