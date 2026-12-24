module "network" {
  source = "../common"

  environment = "nonprod"
  customer    = var.customer
  interfaces  = var.interfaces
}
