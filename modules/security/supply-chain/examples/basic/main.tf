module "supply_chain" {
  source = "../.."

  project_id             = "customer-a-sec-x1"
  location               = "asia-south1"
  vulnerability_scanning = true
  labels                 = { owner = "platform-team" }
  repositories = {
    apps = { writers = ["serviceAccount:build@customer-a-shop-x1.iam.gserviceaccount.com"] }
  }
}
