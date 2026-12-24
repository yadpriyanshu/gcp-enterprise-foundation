# Recover a state file

> **Never rehearsed.** Try every step in a test organization first.

**Who:** a customer administrator. Pipelines can read and write state only during an approved run, and nobody else can.

State buckets keep every earlier version of each state file, in two regions of one continent. Old versions are archived after the period in `noncurrent_version_days`, and the newest 50 are always kept. Deleted objects stay recoverable for 90 days.

## When to use this

- A pipeline stops with *state is missing*: it never plans from an empty state.
- A state file was overwritten by something other than an approved run.
- A region holding the bucket is unavailable. Usually nothing is needed: the bucket serves from the other region.

**Never run bootstrap to recreate a state file.** It would create an empty one, and the next plan would try to build everything again.

## 1. Stop deployments of the root

Ask reviewers not to approve runs of the affected root until you finish.

## 2. Find the version to restore

```bash
gcloud storage ls --all-versions gs://CUSTOMER-stat-SUFFIX-state/ROOT/default.tfstate
```

Each line ends with `#GENERATION`. Pick the newest generation from before the problem. The deployment records show which run wrote which state:

```bash
gcloud storage ls gs://CUSTOMER-stat-SUFFIX-records/ROOT/
```

Archived versions are listed too and restore the same way, but may cost more to read.

## 3. Check it before restoring

```bash
gcloud storage cat gs://CUSTOMER-stat-SUFFIX-state/ROOT/default.tfstate#GENERATION | jq '.serial, .lineage, (.resources | length)'
```

The lineage must match the current file, if one exists. A different lineage means a state from somewhere else.

## 4. Restore

```bash
gcloud storage cp gs://CUSTOMER-stat-SUFFIX-state/ROOT/default.tfstate#GENERATION gs://CUSTOMER-stat-SUFFIX-state/ROOT/default.tfstate
```

If the object was deleted, the same command restores it from its soft-deleted version. Add `--soft-deleted` to `gcloud storage ls` to find it.

## 5. Plan through the pipeline

Start a deployment of the root and read the plan. It should show only what changed in Google Cloud since that version. If it wants to create resources that exist, those were made after the version you restored: adopt them with an `import` block in a reviewed change, never by deleting them.

## Afterwards

- [ ] The next scan reports no drift for the root.
- [ ] Find out how the state was lost or changed. Only approved runs can write it, so anything else is a security incident.
