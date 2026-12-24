mock_provider "google" {}

variables {
  project_id = "example-state"
  location   = "asia-south1"
  verifier   = "serviceAccount:verifier@example.iam.gserviceaccount.com"
  labels = {
    customer_id = "example"
    environment = "bootstrap"
    application = "foundation"
    cost_center = "platform"
    owner       = "platform-team"
  }
  roots = {
    "iam"             = { plan_member = "serviceAccount:iam-plan@x", apply_member = "serviceAccount:iam-apply@x" }
    "networking/prod" = { plan_member = "serviceAccount:net-plan@x", apply_member = "serviceAccount:net-apply@x" }
  }
  interface_readers = {
    "iam plan"         = "serviceAccount:iam-plan@x"
    "iam apply"        = "serviceAccount:iam-apply@x"
    "networking plan"  = "serviceAccount:net-plan@x"
    "networking apply" = "serviceAccount:net-apply@x"
  }
}

run "buckets_are_protected" {
  command = plan

  assert {
    condition     = length(google_storage_bucket.this) == 5
    error_message = "Expected five buckets."
  }

  assert {
    condition = alltrue([for bucket in google_storage_bucket.this :
      bucket.public_access_prevention == "enforced" && bucket.uniform_bucket_level_access && !bucket.force_destroy
    ])
    error_message = "Every bucket must block public access and accidental deletion."
  }

  assert {
    condition     = alltrue([for name in ["bootstrap-state", "state"] : google_storage_bucket.this[name].versioning[0].enabled])
    error_message = "State must be versioned."
  }

  assert {
    condition     = google_storage_bucket.this["plans"].soft_delete_policy[0].retention_duration_seconds == 0 && length(google_storage_bucket.this["plans"].lifecycle_rule) == 1
    error_message = "Plans must really disappear when they expire."
  }

  assert {
    condition     = length(google_storage_bucket.this["records"].retention_policy) == 1 && length(google_storage_bucket.this["interfaces"].retention_policy) == 0
    error_message = "Records are retained; interface files must stay updatable."
  }
}

run "access_is_per_root" {
  command = plan

  assert {
    condition = alltrue([for key, grant in google_storage_managed_folder_iam_member.root :
      strcontains(grant.member, startswith(split("/", key)[1], "iam") ? "iam-" : "net-")
    ])
    error_message = "An identity received access to another root's folder."
  }

  assert {
    condition     = !contains([for grant in google_storage_managed_folder_iam_member.root : grant.bucket], "example-state-bootstrap-state")
    error_message = "No pipeline identity may reach bootstrap state."
  }

  assert {
    condition = alltrue([for key, grant in google_storage_managed_folder_iam_member.root :
      grant.role == "roles/storage.objectViewer" if startswith(key, "state/") && endswith(key, " plan")
    ])
    error_message = "Plan accounts must not write state."
  }

  # Bucket-wide access exists only for interface files and records, and is read-only.
  assert {
    condition     = alltrue([for grant in google_storage_bucket_iam_member.interface_reader : grant.role == "roles/storage.objectViewer" && grant.bucket == "example-state-interfaces"])
    error_message = "Bucket-wide access must be read-only and limited to interface files."
  }
}

run "verifier_can_only_read_and_add_scans" {
  command = plan

  assert {
    condition     = alltrue([for name, grant in google_storage_bucket_iam_member.verifier : grant.role == "roles/storage.objectViewer" && contains(["interfaces", "records"], name)]) && length(google_storage_bucket_iam_member.verifier) == 2
    error_message = "The verifier must not read state or plans, and must not write to a whole bucket."
  }

  assert {
    condition     = google_storage_managed_folder_iam_member.scans.role == "roles/storage.objectCreator" && google_storage_managed_folder.scans.name == "scans/" && endswith(google_storage_managed_folder.scans.bucket, "-records")
    error_message = "The verifier may add scan records only. It must not change or delete them."
  }
}

run "customer_managed_key" {
  command = plan
  variables {
    kms_key_id = "projects/p/locations/asia-south1/keyRings/r/cryptoKeys/k"
  }
  assert {
    condition     = alltrue([for bucket in google_storage_bucket.this : length(bucket.encryption) == 1])
    error_message = "The key must apply to every bucket."
  }
}

run "rejects_bootstrap_root" {
  command = plan
  variables {
    roots = { bootstrap = { plan_member = "serviceAccount:a@x", apply_member = "serviceAccount:b@x" } }
  }
  expect_failures = [var.roots]
}

run "rejects_the_folder_of_scan_records" {
  command = plan
  variables {
    roots = { scans = { plan_member = "serviceAccount:a@x", apply_member = "serviceAccount:b@x" } }
  }
  expect_failures = [var.roots]
}

run "rejects_shared_identity" {
  command = plan
  variables {
    roots = { iam = { plan_member = "serviceAccount:a@x", apply_member = "serviceAccount:a@x" } }
  }
  expect_failures = [var.roots]
}

run "rejects_people_and_public" {
  command = plan
  variables {
    roots = { iam = { plan_member = "allUsers", apply_member = "user:a@example.com" } }
  }
  expect_failures = [var.roots]
}

run "rejects_missing_labels" {
  command = plan
  variables {
    labels = { owner = "x" }
  }
  expect_failures = [var.labels]
}

run "every_root_starts_with_an_empty_state" {
  command = plan

  assert {
    condition = alltrue([
      for root, object in google_storage_bucket_object.initial_state :
      endswith(object.name, "${root}/default.tfstate") && length(jsondecode(object.content).resources) == 0
    ]) && length(google_storage_bucket_object.initial_state) == length(var.roots)
    error_message = "Read-only plan accounts cannot create the first state object."
  }
}

run "old_versions_are_thinned_but_never_below_fifty" {
  command = plan

  assert {
    condition = alltrue([for name in ["bootstrap-state", "state", "interfaces"] : anytrue([
      for rule in google_storage_bucket.this[name].lifecycle_rule : anytrue([
        for c in rule.condition : c.with_state == "ARCHIVED" && c.num_newer_versions == 50 && c.days_since_noncurrent_time == 365
      ])
    ])])
    error_message = "Old versions must be kept for a year and at least 50 deep."
  }

  assert {
    condition     = one([for c in google_storage_bucket.this["plans"].lifecycle_rule[0].condition : c.age]) == 1
    error_message = "Plans can be applied for 24 hours only, so they are deleted after one day."
  }
}

run "dual_region_keeps_state_in_two_regions" {
  command = plan
  variables {
    secondary_location    = "asia-south2"
    lock_record_retention = true
  }

  assert {
    condition = alltrue([for bucket in google_storage_bucket.this :
      bucket.location == "ASIA" && bucket.rpo == "ASYNC_TURBO" &&
      toset(bucket.custom_placement_config[0].data_locations) == toset(["ASIA-SOUTH1", "ASIA-SOUTH2"])
    ])
    error_message = "Every bucket must keep a copy in both regions, replicated within 15 minutes."
  }

  assert {
    condition     = google_storage_bucket.this["records"].retention_policy[0].is_locked
    error_message = "Records retention must be locked when the customer decides so."
  }
}

run "interface_readers_are_one_grant_per_identity" {
  command = plan

  assert {
    condition     = length(google_storage_bucket_iam_member.interface_reader) == 4 && contains(keys(google_storage_bucket_iam_member.interface_reader), "networking plan")
    error_message = "One grant per identity, so removing a root never removes access that another root needs."
  }
}

run "rejects_second_region_on_another_continent" {
  command = plan
  variables {
    secondary_location = "europe-west1"
  }
  expect_failures = [var.secondary_location]
}

run "rejects_same_region_twice" {
  command = plan
  variables {
    secondary_location = "asia-south1"
  }
  expect_failures = [var.secondary_location]
}

run "rejects_people_reading_interfaces" {
  command = plan
  variables {
    interface_readers = { someone = "user:a@example.com" }
  }
  expect_failures = [var.interface_readers]
}
