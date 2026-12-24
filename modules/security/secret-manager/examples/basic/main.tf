module "secrets" {
  source = "../.."

  project_id     = "customer-a-sec-x1"
  location       = "asia-south1"
  value_managers = ["group:security@example.com"]
  labels         = { owner = "platform-team" }
  secrets = {
    payment-api = { readers = ["serviceAccount:app@customer-a-shop-x1.iam.gserviceaccount.com"] }
  }
}
