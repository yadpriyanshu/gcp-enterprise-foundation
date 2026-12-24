module "gke" {
  source = "../common"

  environment = "nonprod"
  customer    = var.customer
  interfaces  = var.interfaces
  network     = var.interfaces["networking/nonprod"]
}
