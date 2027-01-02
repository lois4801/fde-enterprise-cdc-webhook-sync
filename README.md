<div align="center">

<img src="assets/hero-banner.svg" alt="fde-enterprise-cdc-webhook-sync — Deep Petrol & Copper Coral" width="1000">

<br/>

[![CI](https://github.com/lois4801/fde-enterprise-cdc-webhook-sync/actions/workflows/ci.yml/badge.svg?style=flat-square)](https://github.com/lois4801/fde-enterprise-cdc-webhook-sync/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-0B1B21?style=flat-square&labelColor=F97316)
![Dependencies](https://img.shields.io/badge/dependencies-0%20runtime-1E293B?style=flat-square)
![Tests](https://img.shields.io/badge/tests-23%20passing-10B981?style=flat-square)
![License](https://img.shields.io/badge/license-MIT-334155?style=flat-square)

<p><strong>FDE Enterprise CDC & Webhook Sync</strong> — HMAC-signed webhook verification, idempotent ingestion, versioned schema-drift adapters, exponential-backoff DLQ replay, and CRM/ERP reconciliation.</p>

</div>

---

## 1. Architecture & Workflow Visuals

### Visual 1: Fde Cdc Sync Flow

<div align="center">
  <img src="assets/fde-cdc-sync-flow.gif" alt="fde-enterprise-cdc-webhook-sync — Fde Cdc Sync Flow" width="940">
</div>

**What this visual shows and why it matters:** Shows signed CDC webhooks passing through HMAC verification, Idempotency deduplication, Versioned Schema Adaptation, Retry/DLQ delivery, and bidirectional CRM/ERP reconciliation.

---

## 2. Why This Matters

Forward Deployed Engineers spend most integration cycles handling duplicate webhooks, silent customer schema drift, transient downstream outages, and CRM/ERP record divergence. This kit packages all five production integration primitives into a clean, zero-dependency Python blueprint.

---

## 3. Module & Capability Matrix

| Module | Core Primitives | Guarantees & Failure Modes Handled |
| --- | --- | --- |
| `webhook.py` | WebhookVerifier, sign_payload, parse_signature_header | Constant-time HMAC verification with replay-window enforcement and secret rotation |
| `idempotency.py` | IdempotencyStore, IdempotencyConflict | Payload fingerprinting that blocks duplicate writes and catches key reuse mismatches |
| `schema_adapter.py` | SchemaAdapter, AdapterRegistry | Versioned field mapping with explicit drift detection |
| `dlq.py / pipeline.py` | DeliveryEngine, RetryPolicy, IngestionPipeline | Exponential backoff retries, permanent-error fast-DLQ, and safe replay |
| `reconcile.py / cli.py` | reconcile_all, fde-cdc-demo CLI | Deterministic CRM/ERP state reconciliation and end-to-end CLI demo |

---

## 4. Quickstart & Runnable Walkthrough

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
fde-cdc-demo
```

---

## Multi-Language Implementations (TypeScript, Go, Java, C, C# / .NET 8 & SQLite SQL)

Alongside the primary Python package in `src/`, this repository includes native, zero-dependency domain implementations of **Enterprise CDC Idempotency, Backoff & DLQ Sync Engine** under `implementations/` so engineering teams can adopt or benchmark the same core logic across polyglot stacks:

| Language / Runtime | Directory | Run / Verification Command |
| :--- | :--- | :--- |
| **TypeScript (Node 24)** | `implementations/typescript/` | `node --test implementations/typescript/index.test.ts` |
| **Go (1.21+)** | `implementations/go/` | `cd implementations/go && go test -v ./...` |
| **Java (21 LTS)** | `implementations/java/` | `cd implementations/java && javac CoreEngine.java CoreEngineTest.java && java CoreEngineTest` |
| **C (C11 / GCC)** | `implementations/c/` | `gcc -std=c11 -Wall -Wextra -Werror implementations/c/core.c implementations/c/test_core.c -lm -o /tmp/test_core && /tmp/test_core` |
| **C# / .NET 8 (xUnit)** | `implementations/csharp/` | `dotnet test implementations/csharp/CoreEngine.csproj` |
| **SQLite SQL** | `implementations/sql/` | `python3 -c "import sqlite3; c=sqlite3.connect(':memory:'); c.executescript(open('implementations/sql/schema.sql').read()); print('SQLite schema & seed OK')"` |

---

## 5. Verification & Quality Summary

| Check | Status | Details |
| --- | --- | --- |
| Automated Test Suite | Passing (`23` tests) | Covers core paths, boundary conditions, failure/recovery, adversarial inputs, and CLI smoke tests |
| Visual Identity | Bespoke Luxury Theme | `Deep Petrol & Copper Coral` animated SVG hero (`assets/hero-banner.svg`) + animated workflow visual(s) |
| Runtime Footprint | `0 runtime` | Deterministic, local-first execution with reproducible seeds |
| Security & IP Hygiene | Verified (`0` leaks) | Zero secrets, zero private URLs, zero external credentials — see [`SECURITY.md`](SECURITY.md) |

---

## 6. Security & Scope Boundary

This repository is strictly a **standalone, synthetic open-source reference kit** designed for reproducible engineering verification, architecture evaluation, and CI testing. It contains **no production credentials, no private endpoints, and no proprietary application internals**. See [`SECURITY.md`](SECURITY.md) for responsible disclosure guidelines and [`LICENSE`](LICENSE) for MIT licensing terms.
