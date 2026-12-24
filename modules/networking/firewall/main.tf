# Everything is denied and logged unless a rule allows it. The network evaluates this policy
# before any classic firewall rule, so a classic rule made by anyone with access to the host
# project cannot open what is denied here. GKE's own traffic is therefore allowed here too.
locals {
  # Customer rules use priorities 1000 to 1999, so they always come before these.
  foundation = merge(
    {
      egress-internal = {
        priority = 60000, direction = "EGRESS", description = "Own and connected ranges."
        from     = [], to = var.internal_ranges, protocol = "all", ports = []
      }
      egress-google-apis = {
        priority = 60001, direction = "EGRESS", description = "Google APIs over private addresses."
        from     = [], to = var.google_api_ranges, protocol = "tcp", ports = ["443"]
      }
    },
    var.internet_https ? {
      egress-https = {
        priority = 60002, direction = "EGRESS", description = "HTTPS to the internet through Cloud NAT."
        from     = [], to = length(var.internet_https_domains) > 0 ? [] : ["0.0.0.0/0"], protocol = "tcp", ports = ["443"]
        domains  = var.internet_https_domains
      }
    } : {},
    length(var.cluster_ranges) > 0 ? {
      # The cluster's control plane has an address in the node range, so this also covers
      # the control plane reaching nodes and webhooks.
      ingress-gke-internal = {
        priority = 60010, direction = "INGRESS", description = "Nodes, pods and the control plane of the cluster."
        from     = var.cluster_ranges, to = var.cluster_ranges, protocol = "all", ports = []
      }
      ingress-gke-health-checks = {
        priority = 60011, direction = "INGRESS", description = "Google load balancer health checks to the cluster."
        from     = local.health_check_ranges, to = var.cluster_ranges, protocol = "tcp", ports = []
      }
      egress-gke-internal = {
        priority = 60012, direction = "EGRESS", description = "Nodes and pods of the cluster to each other."
        from     = [], to = var.cluster_ranges, protocol = "all", ports = []
      }
    } : {},
  )

  # Google publishes these as the sources of its load balancer health checks.
  health_check_ranges = ["35.191.0.0/16", "130.211.0.0/22"]

  allow = merge(
    { for name, rule in local.foundation : name => merge({ domains = [], target_service_accounts = [] }, rule) },
    { for name, rule in var.rules : "custom-${name}" => merge(rule, { direction = upper(rule.direction), domains = [] }) },
  )
}

resource "google_compute_network_firewall_policy" "this" {
  project     = var.project_id
  name        = var.name
  description = "Allows listed traffic only. Managed by Terraform."
}

resource "google_compute_network_firewall_policy_rule" "allow" {
  for_each = local.allow

  project         = var.project_id
  firewall_policy = google_compute_network_firewall_policy.this.name
  rule_name       = each.key
  priority        = each.value.priority
  direction       = each.value.direction
  action          = "allow"
  description     = each.value.description

  # Empty means every machine on the network.
  target_service_accounts = length(each.value.target_service_accounts) > 0 ? each.value.target_service_accounts : null

  match {
    src_ip_ranges  = length(each.value.from) > 0 ? each.value.from : null
    dest_ip_ranges = length(each.value.to) > 0 ? each.value.to : null
    dest_fqdns     = length(each.value.domains) > 0 ? each.value.domains : null
    layer4_configs {
      ip_protocol = each.value.protocol
      ports       = each.value.ports
    }
  }
}

resource "google_compute_network_firewall_policy_rule" "deny" {
  for_each = { INGRESS = 65000, EGRESS = 65001 }

  project         = var.project_id
  firewall_policy = google_compute_network_firewall_policy.this.name
  rule_name       = "deny-other-${lower(each.key)}"
  priority        = each.value
  direction       = each.key
  action          = "deny"
  description     = "Everything not allowed above."
  enable_logging  = true

  match {
    src_ip_ranges  = each.key == "INGRESS" ? ["0.0.0.0/0"] : null
    dest_ip_ranges = each.key == "EGRESS" ? ["0.0.0.0/0"] : null
    layer4_configs {
      ip_protocol = "all"
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

# Attached last, so the network never runs with only part of the rules.
resource "google_compute_network_firewall_policy_association" "this" {
  project           = var.project_id
  name              = var.name
  firewall_policy   = google_compute_network_firewall_policy.this.name
  attachment_target = var.network_id

  depends_on = [
    google_compute_network_firewall_policy_rule.allow,
    google_compute_network_firewall_policy_rule.deny,
  ]

  lifecycle {
    prevent_destroy = true
  }
}
