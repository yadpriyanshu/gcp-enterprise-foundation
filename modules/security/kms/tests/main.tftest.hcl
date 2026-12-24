mock_provider "google" {}

variables {
  project_id = "customer-a-kms-x1"
  name       = "foundation"
  location   = "asia-south1"
  keys       = ["data", "backup"]
  labels     = { owner = "platform-team" }
}

run "keys_rotate_and_are_protected" {
  command = plan

  assert {
    condition     = alltrue([for key in google_kms_crypto_key.this : key.rotation_period == "7776000s" && key.deletion_policy == "PREVENT" && key.destroy_scheduled_duration == "2592000s"])
    error_message = "Keys must rotate every 90 days, be protected and leave 30 days to undo a destruction."
  }
}

run "only_google_accounts_use_a_key" {
  command = plan
  variables {
    users = { data = ["serviceAccount:service-1@container-engine-robot.iam.gserviceaccount.com"] }
  }
  assert {
    condition = alltrue([for grant in google_kms_crypto_key_iam_member.user :
      grant.crypto_key_id == "projects/customer-a-kms-x1/locations/asia-south1/keyRings/foundation/cryptoKeys/data" && grant.role == "roles/cloudkms.cryptoKeyEncrypterDecrypter"
    ])
    error_message = "Access must cover one key and allow only its use."
  }
}

run "rejects_people_using_a_key" {
  command = plan
  variables {
    users = { data = ["user:a@example.com"] }
  }
  expect_failures = [var.users]
}

run "rejects_invalid_name" {
  command = plan
  variables {
    keys = ["Data Key"]
  }
  expect_failures = [var.keys]
}

run "rejects_global_location" {
  command = plan
  variables {
    location = "global"
  }
  expect_failures = [var.location]
}
