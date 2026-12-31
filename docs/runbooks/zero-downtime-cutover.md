# Runbook: Zero-Downtime Shadow Cutover for Enterprise Webhook and Change-Data-Capture (CDC) Sync

This runbook describes how a Forward Deployed Engineer (FDE) moves a customer from a legacy integration to the webhook and Change-Data-Capture (CDC) sync engine without downtime or data loss.

## Roles

| Role | Responsibility |
| --- | --- |
| Forward Deployed Engineer (FDE) | Owns the cutover plan, monitors metrics, executes rollback if needed |
| Customer integration owner | Approves each phase gate and secret rotation |
| Customer downstream system owner | Confirms record counts and business acceptance |

## Preconditions

- [ ] Webhook signing secret exchanged through the customer's secret manager (never by email or chat).
- [ ] Idempotency store and Dead-Letter Queue (DLQ) storage provisioned and backed up.
- [ ] Schema adapters registered for every source system and schema version in scope.
- [ ] Baseline record counts captured for Customer Relationship Management (CRM) and Enterprise Resource Planning (ERP).
- [ ] Rollback owner and communication channel confirmed.

## Phase 1: Shadow Mode (no writes)

1. Configure the legacy integration to mirror (duplicate) outbound events to the new endpoint.
2. Run the new engine in shadow mode: verify signatures, deduplicate, adapt schemas, and write results to an audit log only.
3. Compare shadow output with legacy output for at least one full business cycle.

**Exit gate:** signature rejection rate explained (0 unexpected), duplicate detection matches sender retry logs, schema adaptation failures = 0 unexplained, shadow vs. legacy canonical records match >= 99.9%.

## Phase 2: Backfill and Reconciliation

1. Export a point-in-time snapshot from both systems.
2. Run the bidirectional reconciler in dry-run mode and review the action plan (`create_in_erp`, `update_crm`, `conflict_manual_review`, ...).
3. Resolve `conflict_manual_review` items with the customer owner.
4. Apply approved actions and re-run reconciliation; expect `noop` for every resolved record (loop-prevention check).

**Exit gate:** reconciliation second pass shows only `noop` or explicitly accepted conflicts.

## Phase 3: Canary Writes

1. Enable writes from the new engine for a small slice (for example 5% of accounts, or one business unit).
2. Keep the legacy integration authoritative for the remaining traffic.
3. Monitor: delivery success rate, retry counts, DLQ depth, end-to-end latency p95, and reconciliation drift.

**Exit gate:** 24 hours with DLQ depth stable, no unexplained drift, and customer owner sign-off.

## Phase 4: Full Cutover

1. Shift 100% of writes to the new engine.
2. Keep the legacy integration running in read-only shadow for the agreed soak period (recommended 7 days).
3. Rotate the webhook secret if it was shared during setup, using the previous-secret overlap so no events are rejected.

## Rollback

Trigger rollback if any of these occur: unexplained reconciliation drift > 0.1%, DLQ depth growing for 15 minutes, or signature failures from legitimate senders.

1. Pause writes from the new engine.
2. Re-enable legacy writes (legacy stayed deployed during the soak period).
3. Replay DLQ entries into the legacy path or hold them for review.
4. Run reconciliation to confirm both systems converge.
5. Write a post-incident review with timeline and corrective actions.

## Monitoring Checklist

| Signal | Healthy | Action if unhealthy |
| --- | --- | --- |
| Signature rejections | Only from unknown sources | Check secret rotation overlap and clock skew |
| Duplicates blocked | Matches sender retries | Investigate sender retry configuration |
| DLQ depth | Stable or decreasing | Inspect reasons; fix adapter or downstream; replay |
| Reconciliation drift | 0 unexplained | Run dry-run reconciliation and review conflicts |
| End-to-end latency p95 | Within customer Service Level Objective (SLO) | Check downstream throttling and backoff settings |
