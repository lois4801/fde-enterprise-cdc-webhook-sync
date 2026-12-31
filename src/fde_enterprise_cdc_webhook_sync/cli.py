"""Command-line interface and JavaScript Object Notation (JSON) / Markdown reports."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .dlq import PermanentError, RetryableError
from .idempotency import IdempotencyStore
from .pipeline import IngestionPipeline
from .reconcile import apply_actions, content_hash, reconcile_all
from .schema_adapter import AdapterRegistry, FieldRule, SchemaAdapter
from .webhook import WebhookVerifier, sign_payload

SECRET = "synthetic-demo-webhook-secret"
NOW = 1_767_200_000


def build_adapters() -> AdapterRegistry:
    registry = AdapterRegistry()
    canonical_rules = [
        FieldRule("account_id", ("account_id",), "string", required=True),
        FieldRule("name", ("name", "account_name", "company"), "string", required=True),
        FieldRule("email", ("email", "contact_email"), "string"),
        FieldRule("status", ("status",), "string", default="active"),
        FieldRule("credit_limit", ("credit_limit", "creditLimit"), "number", default=0.0),
        FieldRule("is_partner", ("is_partner", "partner_flag"), "boolean", default=False),
    ]
    registry.register(SchemaAdapter("crm", "v1", canonical_rules))
    registry.register(SchemaAdapter("crm", "v2", canonical_rules))
    return registry


def run_demo() -> dict[str, Any]:
    verifier = WebhookVerifier(SECRET, clock=lambda: NOW)
    pipeline = IngestionPipeline(verifier, IdempotencyStore(clock=lambda: NOW), build_adapters())
    delivered: list[dict[str, Any]] = []
    failures_left = {"evt-003": 2}

    def sink(record: dict[str, Any]) -> str:
        if "record" not in record:
            raise PermanentError("event still fails schema adaptation; fix the adapter before replaying")
        key = record["event_id"]
        if failures_left.get(key, 0) > 0:
            failures_left[key] -= 1
            raise RetryableError("downstream Enterprise Resource Planning (ERP) API returned 503")
        if record.get("record", {}).get("account_id") == "A-666":
            raise PermanentError("downstream rejected record: account locked")
        delivered.append(record)
        return "ok"

    events = [
        ("evt-001", {"source": "crm", "schema_version": "v1", "event_id": "evt-001", "operation": "upsert",
                     "data": {"account_id": "A-100", "name": "Northwind Traders", "email": "ops@northwind.example", "credit_limit": "15000"}}),
        ("evt-002", {"source": "crm", "schema_version": "v2", "event_id": "evt-002", "operation": "upsert",
                     "data": {"account_id": "A-101", "account_name": "Contoso Ltd", "contact_email": "hello@contoso.example",
                              "creditLimit": 8000, "partner_flag": "yes", "loyalty_tier": "gold"}}),
        ("evt-003", {"source": "crm", "schema_version": "v2", "event_id": "evt-003", "operation": "upsert",
                     "data": {"account_id": "A-102", "company": "Fabrikam", "status": "active"}}),
        ("evt-004", {"source": "crm", "schema_version": "v2", "event_id": "evt-004", "operation": "upsert",
                     "data": {"account_id": "A-666", "name": "Locked Account"}}),
        ("evt-005", {"source": "crm", "schema_version": "v3", "event_id": "evt-005", "operation": "upsert",
                     "data": {"account_id": "A-103", "loyalty_tier": "silver"}}),
    ]
    results = []
    for key, event in events:
        body = json.dumps(event, sort_keys=True).encode("utf-8")
        results.append(pipeline.ingest(body, sign_payload(SECRET, body, NOW - 5), key, sink))

    # Duplicate delivery of evt-001 and a tampered payload.
    body = json.dumps(events[0][1], sort_keys=True).encode("utf-8")
    results.append(pipeline.ingest(body, sign_payload(SECRET, body, NOW - 5), "evt-001", sink))
    tampered = body.replace(b"Northwind", b"Southwind")
    results.append(pipeline.ingest(tampered, sign_payload(SECRET, body, NOW - 5), "evt-006", sink))
    stale = sign_payload(SECRET, body, NOW - 3600)
    results.append(pipeline.ingest(body, stale, "evt-007", sink))

    replay = pipeline.delivery.replay(sink)

    crm = [
        {"id": "A-100", "name": "Northwind Traders", "email": "ops@northwind.example", "status": "active", "credit_limit": 15000.0, "updated_at": 50},
        {"id": "A-101", "name": "Contoso Limited", "email": "hello@contoso.example", "status": "active", "credit_limit": 8000.0, "updated_at": 90},
        {"id": "A-200", "name": "CRM Only Co", "email": "crm@only.example", "status": "active", "credit_limit": 1000.0, "updated_at": 10},
        {"id": "A-300", "name": "Conflict A", "email": "a@conflict.example", "status": "active", "credit_limit": 5.0, "updated_at": 70},
    ]
    erp = [
        {"id": "A-100", "name": "Northwind Traders", "email": "billing@northwind.example", "status": "active", "credit_limit": 15000.0, "updated_at": 60},
        {"id": "A-101", "name": "Contoso Ltd", "email": "hello@contoso.example", "status": "active", "credit_limit": 8000.0, "updated_at": 40},
        {"id": "A-201", "name": "ERP Only Co", "email": "erp@only.example", "status": "inactive", "credit_limit": 0.0, "updated_at": 12},
        {"id": "A-300", "name": "Conflict B", "email": "b@conflict.example", "status": "active", "credit_limit": 5.0, "updated_at": 70},
    ]
    links = {
        "A-100": {"crm_hash": content_hash(crm[0]), "erp_hash": content_hash({**erp[0], "email": "ops@northwind.example"})},
        "A-101": {"crm_hash": content_hash({**crm[1], "name": "Contoso Ltd"}), "erp_hash": content_hash(erp[1])},
    }
    actions = reconcile_all(crm, erp, links)
    crm_after, erp_after, _ = apply_actions(crm, erp, actions)
    second_pass = reconcile_all(crm_after, erp_after, {a.record_id: {"crm_hash": content_hash(next(r for r in crm_after if r["id"] == a.record_id)),
                                                                       "erp_hash": content_hash(next(r for r in erp_after if r["id"] == a.record_id))}
                                                      for a in actions if a.record_id in {r["id"] for r in crm_after} & {r["id"] for r in erp_after}})

    return {
        "webhook_ingestion": results,
        "delivered_records": len(delivered),
        "retry_schedule": pipeline.delivery.retry_schedule,
        "dlq_replay": replay,
        "dlq_depth_after_replay": len(pipeline.delivery.dead_letters),
        "duplicates_blocked": pipeline.idempotency.duplicates_blocked,
        "reconciliation": [a.to_dict() for a in actions],
        "reconciliation_second_pass": [a.to_dict() for a in second_pass],
    }


def to_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Enterprise Webhook and Change-Data-Capture (CDC) Sync Report",
        "",
        "## Webhook Ingestion",
        "",
        "| Idempotency key | Status | Attempts | Detail |",
        "| --- | --- | --- | --- |",
    ]
    for r in report["webhook_ingestion"]:
        detail = r.get("reason") or ", ".join(r.get("adaptations", [])) or "-"
        lines.append(f"| {r['idempotency_key']} | {r['status']} | {r.get('attempts', '-')} | {detail} |")
    lines += [
        "",
        f"- Delivered records: {report['delivered_records']}",
        f"- Duplicates blocked: {report['duplicates_blocked']}",
        f"- Retry schedule (bounded exponential backoff): {report['retry_schedule']}",
        f"- Dead-Letter Queue (DLQ) replay: {report['dlq_replay']}",
        "",
        "## Bidirectional Customer Relationship Management (CRM) / ERP Reconciliation",
        "",
        "| Record | Action | Winner | Reason |",
        "| --- | --- | --- | --- |",
    ]
    for a in report["reconciliation"]:
        lines.append(f"| {a['record_id']} | {a['action']} | {a['winner'] or '-'} | {a['reason']} |")
    lines += ["", "Second pass after applying actions (loop-prevention check):", ""]
    for a in report["reconciliation_second_pass"]:
        lines.append(f"- {a['record_id']}: {a['action']}")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the enterprise webhook and CDC sync demo.")
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args(argv)
    report = run_demo()
    if args.json_out:
        args.json_out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.markdown_out:
        args.markdown_out.write_text(to_markdown(report), encoding="utf-8")
    if not args.json_out and not args.markdown_out:
        print(json.dumps(report, indent=2, sort_keys=True))
    return 0
