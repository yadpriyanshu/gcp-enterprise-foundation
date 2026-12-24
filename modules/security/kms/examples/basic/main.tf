module "keys" {
  source = "../.."

  project_id = "customer-a-kms-x1"
  name       = "foundation"
  location   = "asia-south1"
  keys       = ["data"]
  labels     = { owner = "platform-team" }
}
