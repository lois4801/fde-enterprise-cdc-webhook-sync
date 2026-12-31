<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/hero-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/hero-light.svg">
  <img src="assets/hero-light.svg" alt="fde-enterprise-cdc-webhook-sync — enterprise webhook and change-data-capture integration engine" width="1000">
</picture>

<br/>

[![CI](https://github.com/lois4801/fde-enterprise-cdc-webhook-sync/actions/workflows/ci.yml/badge.svg?style=flat-square)](https://github.com/lois4801/fde-enterprise-cdc-webhook-sync/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-047857?style=flat-square)
![Dependencies](https://img.shields.io/badge/dependencies-0%20runtime-0F766E?style=flat-square)
![Focus](https://img.shields.io/badge/focus-Forward%20Deployed%20Engineering-4338CA?style=flat-square)
![License](https://img.shields.io/badge/license-MIT-334155?style=flat-square)

<p>An enterprise <strong>webhook and Change-Data-Capture (CDC)</strong> integration engine for Forward Deployed Engineering (FDE): Hash-based Message Authentication Code with SHA-256 (<strong>HMAC-SHA256</strong>) signature verification, <strong>idempotency-key</strong> deduplication, a <strong>Dead-Letter Queue (DLQ)</strong> with replay and bounded exponential backoff, a <strong>schema-drift adapter</strong> registry, bidirectional Customer Relationship Management (CRM) / Enterprise Resource Planning (ERP) reconciliation, plus Architecture Decision Records (ADRs) and a zero-downtime cutover runbook.</p>

</div>

<img src="assets/divider.svg" alt="" width="100%">

> [!TIP]
> **Recruiter quick check:** inspect the 4 scoped merged [Pull Requests](https://github.com/lois4801/fde-enterprise-cdc-webhook-sync/pulls?q=is%3Apr+is%3Amerged), read the [Architecture Decision Records](docs/adr/) and the [zero-downtime cutover runbook](docs/runbooks/zero-downtime-cutover.md), and run `python -m fde_enterprise_cdc_webhook_sync --markdown-out report.md`.

## What Is This Repository For? (Plain-English Overview)

Forward Deployed Engineers connect a customer's existing business systems. Those systems send events by webhook or Change-Data-Capture (CDC), retry when unsure, change their data formats over time, and sometimes edit the same record in two places. This engine handles each of those realities safely:

1. **Trust the sender:** verify the HMAC-SHA256 signature and reject stale timestamps that indicate replay.
2. **Process each event once:** idempotency keys block duplicate deliveries and flag key reuse with a different payload.
3. **Survive outages:** retry transient failures with bounded exponential backoff; isolate poison events in the DLQ and replay them after the fix.
4. **Absorb schema drift:** versioned adapters rename fields, coerce types, backfill defaults, and quarantine unknown fields.
5. **Keep both systems consistent:** reconcile CRM and ERP records with change detection that prevents echo loops and routes true conflicts to manual review.

## Animated Workflow

<div align="center">
  <img src="assets/fde-cdc-sync-flow.gif" alt="Enterprise webhook verification, idempotency, schema adaptation, delivery, and reconciliation workflow" width="850">
</div>

**Plain-English Explanation:** A CRM or ERP system sends a signed webhook or CDC event (Step 01). The engine verifies the HMAC-SHA256 signature and timestamp, then checks the idempotency key so retries never create duplicates (Step 02). The schema-drift adapter converts the source payload into the canonical record format (Step 03). Delivery to the downstream system retries temporary failures with bounded exponential backoff, and events that still fail land in the Dead-Letter Queue (DLQ) for later replay (Step 04). The bidirectional reconciler compares both systems, propagates one-sided changes, and sends true conflicts to manual review before the zero-downtime cutover runbook moves the customer over (Step 05).

## Architecture Decision Records and Runbook

| Document | Decision |
| --- | --- |
| [ADR-0001](docs/adr/0001-hmac-sha256-webhook-signatures.md) | HMAC-SHA256 signatures with timestamp tolerance and secret-rotation overlap |
| [ADR-0002](docs/adr/0002-idempotency-and-dead-letter-queue.md) | Idempotency keys plus DLQ with bounded exponential backoff |
| [ADR-0003](docs/adr/0003-schema-drift-adapters-and-bidirectional-reconciliation.md) | Versioned schema adapters and change-detection reconciliation |
| [Zero-downtime cutover runbook](docs/runbooks/zero-downtime-cutover.md) | Shadow mode, backfill, canary writes, full cutover, and rollback |

## Quick Start

```bash
pip install -e ".[dev]"
pytest -v --tb=short
python -m fde_enterprise_cdc_webhook_sync
python -m fde_enterprise_cdc_webhook_sync --json-out report.json --markdown-out report.md
```

## Design Decisions, Tradeoffs & Known Limitations

- **Zero runtime dependencies:** Python standard library only (`hmac`, `hashlib`, `json`).
- **In-memory stores:** idempotency and DLQ state live in memory for deterministic tests; production deployments would use durable storage such as PostgreSQL or Redis.
- **Last-writer-wins with manual review:** conflicts are resolved by `updated_at` unless timestamps tie, which routes to a human.
- **Synthetic secrets and records only:** demo secrets, accounts, and events are fictional.

## Scoped Pull Request History

| PR | Branch | Scope |
|---|---|---|
| [#1](https://github.com/lois4801/fde-enterprise-cdc-webhook-sync/pull/1) | `feat/core-schemas` | HMAC-SHA256 verification, idempotency store, schema adapter contracts + unit tests |
| [#2](https://github.com/lois4801/fde-enterprise-cdc-webhook-sync/pull/2) | `feat/core-engine` | DLQ with replay and backoff, ingestion pipeline, bidirectional reconciler + tests |
| [#3](https://github.com/lois4801/fde-enterprise-cdc-webhook-sync/pull/3) | `feat/cli-and-reporting` | Command-line demo, JSON and Markdown reports + integration tests |
| [#4](https://github.com/lois4801/fde-enterprise-cdc-webhook-sync/pull/4) | `docs/animated-readme-and-architecture` | ADRs, zero-downtime cutover runbook, Dark/Light SVG hero banners, workflow GIF, and executive README |
