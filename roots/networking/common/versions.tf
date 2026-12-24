terraform {
  required_version = ">= 1.17.0, < 2.0.0"

  required_providers {
    # Without this declaration the tests would silently use the real provider, not the mock.
    # tflint-ignore: terraform_unused_required_providers
    google = {
      source  = "hashicorp/google"
      version = ">= 8.12.0, < 9.0.0"
    }
  }
}
