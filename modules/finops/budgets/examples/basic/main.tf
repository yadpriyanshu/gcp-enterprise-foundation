module "budget" {
  source = "../.."

  billing_account_id = "AAAAAA-BBBBBB-CCCCCC"
  organization_id    = "123456789012"
  project_id         = "customer-a-fin-x1"
  name               = "customer-a monthly budget"
  amount             = 3000
  currency           = "INR"
  thresholds         = [0.5, 0.8, 1]
  emails             = ["finance@example.com"]
}
