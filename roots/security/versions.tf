terraform {
  required_version = "~> 1.17.3"

  # The pipeline supplies the bucket and prefix.
  backend "gcs" {}

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "8.12.0"
    }
  }
}
