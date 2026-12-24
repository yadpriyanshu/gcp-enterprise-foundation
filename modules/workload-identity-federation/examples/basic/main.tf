module "federation" {
  source = "../.."

  project_id           = "example-identity"
  project_number       = "123456789012"
  github_repository_id = "111"
  github_owner_id      = "222"
  framework_repository = "example-org/gcp-enterprise-foundation"
  framework_refs       = ["refs/tags/v1.0.0"]
  environments         = ["plan-networking", "apply-networking"]
}
