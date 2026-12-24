resource "google_org_policy_policy" "baseline" {
  for_each = var.policies

  name   = "organizations/${var.organization_id}/policies/${each.key}"
  parent = "organizations/${var.organization_id}"

  spec {
    rules {
      enforce  = each.value.enforce ? "TRUE" : null
      deny_all = each.value.deny_all ? "TRUE" : null

      dynamic "values" {
        for_each = length(each.value.allowed_values) > 0 ? [each.value.allowed_values] : []
        content {
          allowed_values = values.value
        }
      }
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

# A policy set on a project or folder replaces the organization's, so each of these is a
# deliberate, approved weakening. Removing one restores the baseline, so it can be destroyed.
# A list constraint is never lifted completely: the exception keeps the baseline's values and
# adds only the values that were approved, such as one more region or one named instance.
resource "google_org_policy_policy" "exception" {
  for_each = var.exceptions

  name   = "${each.value.scope}/policies/${each.value.constraint}"
  parent = each.value.scope

  spec {
    # List policies would otherwise merge with the parent, where a denial always wins.
    inherit_from_parent = var.policies[each.value.constraint].enforce ? null : false

    rules {
      enforce = var.policies[each.value.constraint].enforce ? "FALSE" : null

      dynamic "values" {
        for_each = var.policies[each.value.constraint].enforce ? [] : [1]
        content {
          allowed_values = distinct(concat(var.policies[each.value.constraint].allowed_values, each.value.allowed_values))
        }
      }
    }
  }

  depends_on = [google_org_policy_policy.baseline]
}
