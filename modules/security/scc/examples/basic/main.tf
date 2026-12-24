module "scc" {
  source = "../.."

  organization_id = "123456789012"
  project_id      = "customer-a-sec-x1"
  name            = "security-findings"
  regions         = ["asia-south1"]
  labels          = { owner = "platform-team" }
}
