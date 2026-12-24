mock_provider "google" {}

variables {
  project_id     = "customer-a-sec-x1"
  location       = "asia-south1"
  value_managers = ["group:security@example.com"]
  labels         = { owner = "platform-team" }
  secrets = {
    payment = { readers = ["serviceAccount:app@customer-a-shop-x1.iam.gserviceaccount.com"] }
    vpn     = {}
  }
}

run "separates_readers_from_managers" {
  assert {
    condition     = jsonencode(keys(google_secret_manager_secret_iam_member.reader)) == jsonencode(["payment serviceAccount:app@customer-a-shop-x1.iam.gserviceaccount.com"])
    error_message = "A reader must get only its own secret."
  }

  assert {
    condition     = length(google_secret_manager_secret_iam_member.value_manager) == 2 && alltrue([for grant in google_secret_manager_secret_iam_member.value_manager : grant.role == "roles/secretmanager.secretVersionAdder"])
    error_message = "Managers must be able to add values to every secret, and only that."
  }

  assert {
    condition     = alltrue([for secret in google_secret_manager_secret.this : secret.deletion_protection && length(secret.replication[0].auto) == 0])
    error_message = "Secrets must be protected and stay in the chosen region."
  }
}

run "people_cannot_read" {
  command = plan
  variables {
    secrets = { payment = { readers = ["user:a@example.com"] } }
  }
  expect_failures = [var.secrets]
}

run "encrypts_with_the_customer_key" {
  command = plan
  variables {
    kms_key_id = "projects/customer-a-kms-x1/locations/asia-south1/keyRings/foundation/cryptoKeys/data"
  }
  assert {
    condition     = alltrue([for secret in google_secret_manager_secret.this : one(one(one(secret.replication[0].user_managed).replicas).customer_managed_encryption).kms_key_name == var.kms_key_id])
    error_message = "Every value must be encrypted with the customer's data key when one is given."
  }
}

run "rejects_a_key_in_another_region" {
  command = plan
  variables {
    kms_key_id = "projects/customer-a-kms-x1/locations/us-central1/keyRings/foundation/cryptoKeys/data"
  }
  expect_failures = [var.kms_key_id]
}

run "a_secret_can_name_its_own_managers" {
  command   = plan
  state_key = "own_managers"
  variables {
    secrets = {
      payment = { readers = [], value_managers = ["group:payments@example.com"] }
      other   = {}
    }
  }
  assert {
    condition     = jsonencode(sort(keys(google_secret_manager_secret_iam_member.value_manager))) == jsonencode(["other group:security@example.com", "payment group:payments@example.com"])
    error_message = "Managers of one secret must not receive the others."
  }
}
