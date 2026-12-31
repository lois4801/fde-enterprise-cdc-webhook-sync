"""End-to-end webhook ingestion pipeline tying together signature verification, idempotency,
schema adaptation, delivery with retries, and the Dead-Letter Queue (DLQ)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

from .dlq import DeliveryEngine, PermanentError, RetryPolicy
from .idempotency import IdempotencyConflict, IdempotencyStore
from .schema_adapter import AdapterRegistry, SchemaDriftError
from .webhook import SignatureError, WebhookVerifier


@dataclass
class IngestionPipeline:
    verifier: WebhookVerifier
    idempotency: IdempotencyStore
    adapters: AdapterRegistry
    delivery: DeliveryEngine = field(default_factory=lambda: DeliveryEngine(RetryPolicy()))
    audit: list[dict[str, Any]] = field(default_factory=list)

    def ingest(self, body: bytes, signature_header: str | None, idempotency_key: str,
               sink: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
        def log(status: str, **extra: Any) -> dict[str, Any]:
            entry = {"idempotency_key": idempotency_key, "status": status, **extra}
            self.audit.append(entry)
            return entry

        try:
            self.verifier.verify(body, signature_header)
        except SignatureError as exc:
            return log("rejected_signature", reason=str(exc))
        try:
            first_time = self.idempotency.begin(idempotency_key, body)
        except IdempotencyConflict as exc:
            return log("rejected_idempotency_conflict", reason=str(exc))
        if not first_time:
            return log("duplicate_ignored", previous_result=self.idempotency.result_for(idempotency_key))
        try:
            event = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.idempotency.complete(idempotency_key, "invalid_json")
            return log("rejected_invalid_json")
        try:
            adapter = self.adapters.resolve(str(event.get("source", "")), event.get("schema_version"))
            adapted = adapter.adapt(dict(event.get("data", {})))
        except SchemaDriftError as exc:
            self.delivery.deliver(idempotency_key, event, _raise_permanent(str(exc)))
            self.idempotency.complete(idempotency_key, "schema_drift")
            return log("dead_lettered", reason=f"schema drift: {exc}")
        canonical = {
            "event_id": event.get("event_id", idempotency_key),
            "operation": event.get("operation", "upsert"),
            "source": event.get("source"),
            "adapter_version": adapter.version,
            "record": adapted.record,
            "unknown_fields": adapted.unknown_fields,
            "adaptations": adapted.applied,
        }
        outcome = self.delivery.deliver(idempotency_key, canonical, sink)
        self.idempotency.complete(idempotency_key, outcome["status"])
        return log(outcome["status"], attempts=outcome["attempts"], adaptations=adapted.applied)


def _raise_permanent(reason: str) -> Callable[[dict[str, Any]], Any]:
    def handler(_: dict[str, Any]) -> Any:
        raise PermanentError(reason)
    return handler
