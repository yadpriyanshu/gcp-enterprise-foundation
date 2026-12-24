mock_provider "google" {}

variables {
  project_id        = "customer-a-netp-x1"
  name              = "prod"
  network_id        = "projects/customer-a-netp-x1/global/networks/prod"
  internal_ranges   = ["10.0.0.0/16"]
  google_api_ranges = ["199.36.153.8/30"]
  internet_https    = false
  rules = {
    app = { description = "Office to the application.", direction = "ingress", priority = 1000, from = ["192.168.0.0/24"], to = ["10.0.0.0/20"], protocol = "tcp", ports = ["443"] }
  }
}

run "denies_and_logs_the_rest" {
  assert {
    condition     = alltrue([for rule in google_compute_network_firewall_policy_rule.deny : rule.action == "deny" && rule.enable_logging])
    error_message = "Traffic that no rule allows must be denied and logged."
  }

  assert {
    condition     = max([for rule in google_compute_network_firewall_policy_rule.allow : rule.priority]...) < 65000
    error_message = "Allow rules must be evaluated before the final deny rules."
  }

  assert {
    condition     = jsonencode(keys(google_compute_network_firewall_policy_rule.allow)) == jsonencode(["custom-app", "egress-google-apis", "egress-internal"])
    error_message = "The internet must stay closed unless it is switched on."
  }
}

run "https_on_request" {
  command = plan
  variables {
    internet_https = true
  }
  assert {
    condition     = one(google_compute_network_firewall_policy_rule.allow["egress-https"].match[0].layer4_configs[0].ports) == "443"
    error_message = "Only HTTPS may leave for the internet by default."
  }
}

run "rejects_open_source" {
  command = plan
  variables {
    rules = { app = { description = "Open to everyone.", direction = "ingress", priority = 1000, from = ["0.0.0.0/0"], to = ["10.0.0.0/20"], protocol = "tcp", ports = ["22"] } }
  }
  expect_failures = [var.rules]
}

run "rejects_reserved_priority" {
  command = plan
  variables {
    rules = { app = { description = "Below the final deny.", direction = "egress", priority = 65002, from = ["10.0.0.0/20"], to = ["10.1.0.0/16"], protocol = "tcp", ports = ["25"] } }
  }
  expect_failures = [var.rules]
}

run "https_only_to_listed_domains" {
  command = plan
  variables {
    internet_https         = true
    internet_https_domains = ["pypi.org", "files.pythonhosted.org"]
  }
  assert {
    condition     = google_compute_network_firewall_policy_rule.allow["egress-https"].match[0].dest_ip_ranges == null
    error_message = "A domain list replaces the whole internet."
  }
  assert {
    condition     = length(google_compute_network_firewall_policy_rule.allow["egress-https"].match[0].dest_fqdns) == 2
    error_message = "Only the listed domains may be reached."
  }
}

run "cluster_traffic_is_allowed_explicitly" {
  command = plan
  variables {
    cluster_ranges = ["10.0.0.0/20", "10.4.0.0/14"]
  }
  assert {
    condition     = contains(google_compute_network_firewall_policy_rule.allow["ingress-gke-health-checks"].match[0].src_ip_ranges, "35.191.0.0/16")
    error_message = "Google's health checks must reach the cluster, or its load balancers fail."
  }
  assert {
    condition     = jsonencode(google_compute_network_firewall_policy_rule.allow["ingress-gke-internal"].match[0].src_ip_ranges) == jsonencode(["10.0.0.0/20", "10.4.0.0/14"])
    error_message = "Only the cluster's own ranges may reach each other."
  }
}

run "rule_can_target_one_service_account" {
  command = plan
  variables {
    rules = { app = { description = "Office to one service.", direction = "ingress", priority = 1000, from = ["192.168.0.0/24"], to = ["10.0.0.0/20"], protocol = "tcp", ports = ["443"], target_service_accounts = ["web-app@customer-a-gkep-x1.iam.gserviceaccount.com"] } }
  }
  assert {
    condition     = one(google_compute_network_firewall_policy_rule.allow["custom-app"].target_service_accounts) == "web-app@customer-a-gkep-x1.iam.gserviceaccount.com"
    error_message = "A rule must be able to apply to one workload only."
  }
}

run "rejects_any_protocol_to_the_internet" {
  command = plan
  variables {
    rules = { leak = { description = "Everything to everyone.", direction = "egress", priority = 1000, from = ["10.0.0.0/20"], to = ["0.0.0.0/0"], protocol = "all", ports = [] } }
  }
  expect_failures = [var.rules]
}

run "rejects_every_port_to_the_internet" {
  command = plan
  variables {
    rules = { leak = { description = "Every TCP port out.", direction = "egress", priority = 1000, from = ["10.0.0.0/20"], to = ["0.0.0.0/0"], protocol = "tcp", ports = ["0-65535"] } }
  }
  expect_failures = [var.rules]
}

run "allows_named_ports_to_the_internet" {
  command = plan
  variables {
    rules = { smtp = { description = "Mail to the provider.", direction = "egress", priority = 1000, from = ["10.0.0.0/20"], to = ["0.0.0.0/0"], protocol = "tcp", ports = ["587"] } }
  }
}
