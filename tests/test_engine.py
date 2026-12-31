import json

import pytest

from fde_enterprise_cdc_webhook_sync.schema_adapter import AdapterRegistry, FieldRule, SchemaAdapter

SECRET = "synthetic-demo-webhook-secret"


def build_adapters() -> AdapterRegistry:
    registry = AdapterRegistry()
    rules = [
        FieldRule("account_id", ("account_id",), "string", required=True),
        FieldRule("name", ("name", "account_name", "company"), "string", required=True),
        FieldRule("email", ("email", "contact_email"), "string"),
        FieldRule("status", ("status",), "string", default="active"),
        FieldRule("credit_limit", ("credit_limit", "creditLimit"), "number", default=0.0),
        FieldRule("is_partner", ("is_partner", "partner_flag"), "boolean", default=False),
    ]
    registry.register(SchemaAdapter("crm", "v1", rules))
    registry.register(SchemaAdapter("crm", "v2", rules))
    return registry
from fde_enterprise_cdc_webhook_sync.dlq import DeliveryEngine, PermanentError, RetryPolicy, RetryableError, backoff_delay
from fde_enterprise_cdc_webhook_sync.idempotency import IdempotencyConflict, IdempotencyStore
from fde_enterprise_cdc_webhook_sync.pipeline import IngestionPipeline
from fde_enterprise_cdc_webhook_sync.reconcile import apply_actions, content_hash, reconcile_all, reconcile_record
from fde_enterprise_cdc_webhook_sync.webhook import SignatureError, WebhookVerifier, parse_signature_header, sign_payload

NOW = 1_767_200_000


def test_backoff_is_exponential_and_bounded():
    assert [backoff_delay(i, 1.0, 2.0, 10.0) for i in range(1, 6)] == [1.0, 2.0, 4.0, 8.0, 10.0]
    with pytest.raises(ValueError):
        backoff_delay(0)


def test_dlq_after_retry_budget_and_successful_replay():
    engine = DeliveryEngine(RetryPolicy(max_attempts=3))
    calls = {"n": 0}

    def flaky(_):
        calls["n"] += 1
        if calls["n"] <= 3:
            raise RetryableError("503")
        return "ok"

    outcome = engine.deliver("e1", {"x": 1}, flaky)
    assert outcome["status"] == "dead_lettered" and outcome["attempts"] == 3
    assert [s["delay_seconds"] for s in engine.retry_schedule] == [1.0, 2.0]
    replay = engine.replay(flaky)
    assert replay["replayed"] == ["e1"] and replay["dlq_depth"] == 0


def test_permanent_error_skips_retries():
    engine = DeliveryEngine(RetryPolicy(max_attempts=5))

    def bad(_):
        raise PermanentError("invalid")

    outcome = engine.deliver("e2", {}, bad)
    assert outcome["attempts"] == 1 and len(engine.dead_letters) == 1
    assert engine.replay(bad)["still_failed"] == ["e2"]
    assert engine.dead_letters[0].replay_count == 1


def test_pipeline_rejects_bad_signature_and_duplicates():
    pipeline = IngestionPipeline(WebhookVerifier(SECRET, clock=lambda: NOW), IdempotencyStore(clock=lambda: NOW), build_adapters())
    event = {"source": "crm", "schema_version": "v1", "event_id": "e", "data": {"account_id": "A", "name": "N"}}
    body = json.dumps(event).encode()
    sink_calls = []
    sink = lambda r: sink_calls.append(r)
    assert pipeline.ingest(body, "t=1,v1=00", "k", sink)["status"] == "rejected_signature"
    assert pipeline.ingest(body, sign_payload(SECRET, body, NOW), "k", sink)["status"] == "delivered"
    assert pipeline.ingest(body, sign_payload(SECRET, body, NOW), "k", sink)["status"] == "duplicate_ignored"
    assert len(sink_calls) == 1
    bad_json = b"{oops"
    assert pipeline.ingest(bad_json, sign_payload(SECRET, bad_json, NOW), "k2", sink)["status"] == "rejected_invalid_json"


def _rec(i, name, ts, email="e@example.test"):
    return {"id": i, "name": name, "email": email, "status": "active", "credit_limit": 1.0, "updated_at": ts}


def test_reconcile_create_noop_and_one_sided_changes():
    assert reconcile_record(_rec("1", "a", 1), None, None).action == "create_in_erp"
    assert reconcile_record(None, _rec("1", "a", 1), None).action == "create_in_crm"
    assert reconcile_record(_rec("1", "a", 1), _rec("1", "a", 2), None).action == "noop"
    crm, erp = _rec("1", "new", 5), _rec("1", "old", 1)
    link = {"crm_hash": content_hash(_rec("1", "old", 1)), "erp_hash": content_hash(erp)}
    action = reconcile_record(crm, erp, link)
    assert action.action == "update_erp" and action.winner == "crm"


def test_reconcile_conflict_resolution_and_loop_prevention():
    crm, erp = _rec("2", "crm-edit", 9), _rec("2", "erp-edit", 4)
    link = {"crm_hash": "stale", "erp_hash": "stale"}
    action = reconcile_record(crm, erp, link)
    assert action.action == "update_erp" and action.winner == "crm"
    tie = reconcile_record(_rec("3", "x", 7), _rec("3", "y", 7), link)
    assert tie.action == "conflict_manual_review"
    actions = reconcile_all([crm], [erp], {"2": link})
    crm_after, erp_after, links = apply_actions([crm], [erp], actions)
    assert reconcile_all(crm_after, erp_after, links)[0].action == "noop"
