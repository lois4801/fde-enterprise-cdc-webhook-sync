# ADR-0003: Absorb Schema Drift with a Versioned Adapter Registry and Reconcile Bidirectional Sync by Change Detection

- **Status:** Accepted
- **Date:** 2026-12-31
- **Deciders:** Forward Deployed Engineering (FDE) integration team

## Context

Customer source systems evolve independently: fields get renamed (`account_name` to `name`), types change (numbers sent as strings), new fields appear, and optional fields disappear. Separately, when both the Customer Relationship Management (CRM) and Enterprise Resource Planning (ERP) systems can edit the same record, naive "copy latest" sync creates echo loops and silent overwrites.

## Decision

- Maintain an adapter registry keyed by `(source_system, schema_version)`. Each adapter maps accepted source names to canonical fields, coerces types, backfills defaults, and quarantines unknown fields for review. Unknown versions fall back to the latest registered adapter for that source.
- Events that cannot satisfy required canonical fields go to the Dead-Letter Queue (DLQ) rather than being dropped.
- For bidirectional sync, store the content hash of each side at the last successful sync. On reconciliation:
  - identical content: no operation;
  - only one side changed since the last sync: propagate that side;
  - both sides changed: last-writer-wins by `updated_at`, unless timestamps tie, in which case route to manual review.

## Consequences

- Source schema changes are handled by configuration, not emergency code changes.
- Echo loops are prevented because a propagated value produces identical hashes on the next pass.
- True conflicts with identical timestamps are surfaced to humans instead of being silently overwritten.

## Alternatives Considered

- **Strict schema validation that rejects drift:** safest for data quality but causes outages on harmless additive changes.
- **Timestamp-only conflict resolution:** cannot distinguish one-sided edits from echoes when clocks differ.
