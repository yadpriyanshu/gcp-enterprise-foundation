# Stage 9: tells people when the audit logs or security findings need attention.
locals {
  customer_id   = var.customer.metadata.customer_id
  spec          = var.customer.spec
  project_ids   = var.interfaces.projects.project_ids
  audit_bucket  = var.interfaces["audit-kms"].audit_bucket_id
  findings      = var.interfaces.security.findings_topic_id
  break_glass   = local.spec.access.break_glass_accounts
  audit_volume  = "metric.type=\"logging.googleapis.com/billing/log_bucket_bytes_ingested\" AND resource.type=\"global\" AND metric.label.log_bucket_id=\"${basename(local.audit_bucket)}\""
  topic_volume  = local.findings == null ? "" : "metric.type=\"pubsub.googleapis.com/topic/send_request_count\" AND resource.type=\"pubsub_topic\" AND resource.label.project_id=\"${split("/", local.findings)[1]}\" AND resource.label.topic_id=\"${basename(local.findings)}\""
  baseline      = yamldecode(file("${path.module}/../../baselines/alerts.yaml")).alerts
  emergency     = join(" OR ", [for email in sort(local.break_glass) : "\"${email}\""])
  log_alerts    = { for key, alert in local.baseline : key => merge(alert, { filter = local.filters[key] }) if length(local.break_glass) > 0 || !strcontains(alert.filter, "{break_glass}") }
  metric_alerts = merge(local.logs_stopped, local.findings == null ? {} : local.new_findings, local.spec.gke.enabled ? local.backups : {})

  filters = {
    for key, alert in local.baseline : key => replace(replace(replace(replace(alert.filter,
      "{customer}", local.customer_id),
      "{suffix}", local.spec.projects.id_suffix),
      "{organization}", local.spec.organization.organization_id),
    "{break_glass}", local.emergency)
  }

  # Without audit logs every other alert would stay silent. 21 hours and the 2 hours over
  # which Google reports volume stay within the longest silence it can detect, one day.
  logs_stopped = {
    audit-logs-stopped = {
      title        = "Audit logs stopped arriving"
      severity     = "CRITICAL"
      filter       = local.audit_volume
      period       = "7200s"
      silence      = "75600s"
      instructions = "No audit log has reached the audit bucket for almost a day, so the other alerts cannot work. Check that the organization's log sink `audit` exists, is enabled and can write to the bucket. Run the iam and audit-kms stages again to restore it."
    }
  }

  new_findings = {
    security-findings = {
      title        = "New serious security findings"
      severity     = "CRITICAL"
      filter       = local.topic_volume
      period       = "600s"
      silence      = null
      instructions = "Security Command Center published active findings of high or critical severity. Open Security Command Center for the organization, sort by time and deal with the newest first. This email does not name them."
    }
  }

  # Each measurement of this metric is one finished backup. Its value is the time it took.
  backup_results = "metric.type=\"gkebackup.googleapis.com/backup_completion_times\" AND resource.type=\"gkebackup.googleapis.com/BackupPlan\" AND metric.label.state="

  # Google can notice silence of at most a day. That is too short for daily backups, so only
  # the profiles with more frequent backups have the second alert.
  backup_silence = { BUSINESS = { period = "14400s", silence = "14400s" }, CRITICAL = { period = "3600s", silence = "7200s" } }
  backups = merge(
    {
      backup-failed = {
        title        = "Cluster backup failed"
        severity     = "ERROR"
        filter       = "${local.backup_results}\"FAILED\""
        period       = "600s"
        silence      = null
        reducer      = "REDUCE_COUNT"
        group_by     = ["resource.label.backup_plan_id"]
        instructions = "A backup of a Kubernetes cluster failed. Google tries again, so check whether a later one succeeded. Open Backup for GKE in the backup project and read the reason on the failed backup. Until one succeeds, the newest work in that cluster cannot be restored."
      }
    },
    { for profile, limit in local.backup_silence : "backups-stopped" => {
      title        = "Cluster backups stopped"
      severity     = "CRITICAL"
      filter       = "${local.backup_results}\"SUCCEEDED\""
      period       = limit.period
      silence      = limit.silence
      reducer      = "REDUCE_COUNT"
      group_by     = ["resource.label.backup_plan_id"]
      instructions = "No backup of this cluster has succeeded for longer than the recovery profile allows. Open Backup for GKE in the backup project and check that its plan is active and not paused. Google skips backups while it upgrades a cluster, so check that first."
    } if profile == local.spec.backup.profile },
  )

  labels = {
    customer_id = local.customer_id
    environment = "shared"
    application = "foundation"
    cost_center = local.spec.projects.cost_center
    owner       = local.spec.projects.owner
  }
}

module "alerting" {
  source = "../../modules/observability/alerting"

  project_id         = local.project_ids["logs"]
  monitored_projects = [for key, id in local.project_ids : id if key != "logs"]
  log_bucket         = local.audit_bucket
  emails             = local.spec.monitoring.alert_emails
  log_alerts         = local.log_alerts
  metric_alerts      = local.metric_alerts
  labels             = local.labels
}

module "dashboards" {
  source = "../../modules/observability/dashboards"

  project_id = local.project_ids["logs"]
  dashboards = {
    foundation = {
      title = "Foundation overview"
      charts = concat(
        [for key, name in module.alerting.log_metric_names : {
          title    = local.log_alerts[key].title
          filter   = "metric.type=\"logging.googleapis.com/user/${name}\" AND resource.type=\"logging_bucket\""
          group_by = ["metric.label.principal"]
        }],
        local.findings == null ? [] : [{ title = "Security findings published", filter = local.topic_volume, group_by = [] }],
        [
          { title = "Audit log volume", filter = local.audit_volume, group_by = [] },
          {
            title    = "Outbound packets dropped by Cloud NAT"
            filter   = "metric.type=\"router.googleapis.com/nat/dropped_sent_packets_count\" AND resource.type=\"nat_gateway\""
            group_by = ["resource.label.project_id", "metric.label.reason"]
          },
        ],
      )
    }
  }

  # A chart of a metric in another project needs that project in the scope first.
  depends_on = [module.alerting]
}
