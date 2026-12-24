mock_provider "google" {
  mock_resource "google_service_account" {
    defaults = {
      name = "projects/example-identity/serviceAccounts/mock@example-identity.iam.gserviceaccount.com"
    }
  }
}

variables {
  project_id = "example-identity"
}

run "creates_accounts_and_grants" {
  variables {
    accounts = {
      "tf-apply-networking" = {
        display_name  = "Networking apply"
        impersonators = { github = "principalSet://iam.googleapis.com/projects/1/locations/global/workloadIdentityPools/github/attribute.environment/apply-networking" }
      }
      "tf-verifier" = { display_name = "Verifier" }
    }
  }

  assert {
    condition     = length(google_service_account.this) == 2 && length(google_service_account_iam_member.federated) == 1
    error_message = "Expected two accounts and one impersonation grant."
  }

  assert {
    condition     = alltrue([for grant in google_service_account_iam_member.federated : grant.role == "roles/iam.workloadIdentityUser"])
    error_message = "Federated principals must receive only the workload identity role."
  }
}

run "rejects_whole_pool" {
  command = plan
  variables {
    accounts = {
      "tf-apply-networking" = {
        display_name  = "x"
        impersonators = { github = "principalSet://iam.googleapis.com/projects/1/locations/global/workloadIdentityPools/github/*" }
      }
    }
  }
  expect_failures = [var.accounts]
}

run "rejects_public" {
  command = plan
  variables {
    accounts = {
      "tf-apply-networking" = { display_name = "x", impersonators = { github = "allUsers" } }
    }
  }
  expect_failures = [var.accounts]
}

run "rejects_bad_id" {
  command = plan
  variables {
    accounts = { "TF" = { display_name = "x" } }
  }
  expect_failures = [var.accounts]
}
