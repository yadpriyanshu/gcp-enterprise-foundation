mock_provider "google" {}

variables {
  host_project_id = "customer-a-netp-x1"
  subnet_regions  = { app = "asia-south1", gke = "asia-south1" }
  service_projects = {
    shop = { project_id = "customer-a-shop-x1", project_number = "111", subnets = ["app"] }
  }
}

run "shares_named_subnets_only" {
  assert {
    condition     = jsonencode(keys(google_compute_subnetwork_iam_member.this)) == jsonencode(["shop app"])
    error_message = "A project must not get a subnet that is not listed for it."
  }

  assert {
    condition     = google_compute_subnetwork_iam_member.this["shop app"].member == "serviceAccount:111@cloudservices.gserviceaccount.com"
    error_message = "Access must go to the project's own Google account."
  }
}

run "clusters_need_a_second_account" {
  state_key = "clusters"
  variables {
    service_projects = {
      shop = { project_id = "customer-a-shop-x1", project_number = "111", subnets = ["app"] }
      gkep = { project_id = "customer-a-gkep-x1", project_number = "222", subnets = ["gke"], clusters = true }
    }
  }
  assert {
    condition = jsonencode({ for key, grant in google_compute_subnetwork_iam_member.this : key => grant.member }) == jsonencode({
      "gkep gke"          = "serviceAccount:222@cloudservices.gserviceaccount.com"
      "gkep gke clusters" = "serviceAccount:service-222@container-engine-robot.iam.gserviceaccount.com"
      "shop app"          = "serviceAccount:111@cloudservices.gserviceaccount.com"
    })
    error_message = "Google's cluster account may use only the subnet for clusters."
  }
}

run "rejects_project_without_subnet" {
  command = plan
  variables {
    service_projects = { shop = { project_id = "customer-a-shop-x1", project_number = "111", subnets = [] } }
  }
  expect_failures = [var.service_projects]
}
