import pytest

from fde_enterprise_cdc_webhook_sync.cli import main as cli_main, run_demo, to_markdown
from fde_enterprise_cdc_webhook_sync.dlq import DeliveryEngine, PermanentError, RetryPolicy, backoff_delay
from fde_enterprise_cdc_webhook_sync.idempotency import IdempotencyConflict, IdempotencyStore
from fde_enterprise_cdc_webhook_sync.reconcile import content_hash, reconcile_all
from fde_enterprise_cdc_webhook_sync.webhook import SignatureError, WebhookVerifier, sign_payload


def test_backoff_delay_caps_at_max_seconds():
    assert backoff_delay(attempt=10, base_seconds=1.0, factor=2.0, max_seconds=30.0) == 30.0
    assert backoff_delay(attempt=1, base_seconds=1.0, factor=2.0, max_seconds=30.0) == 1.0


def test_idempotency_store_conflict_on_different_payload():
    store = IdempotencyStore()
    is_new = store.begin("key-1", b'{"amount": 100}')
    assert is_new is True
    store.complete("key-1", {"status": "ok"})
    is_new2 = store.begin("key-1", b'{"amount": 100}')
    assert is_new2 is False
    assert store.result_for("key-1") == {"status": "ok"}
    with pytest.raises(IdempotencyConflict):
        store.begin("key-1", b'{"amount": 999}')


def test_delivery_engine_permanent_error_goes_straight_to_dlq():
    engine = DeliveryEngine(RetryPolicy(max_attempts=3, base_seconds=0.0, factor=1.0, max_seconds=0.0))
    calls = {"n": 0}
    def sink(_ev):
        calls["n"] += 1
        raise PermanentError("bad schema")
    res = engine.deliver("evt-perm", {"id": 1}, sink)
    assert res["status"] == "dead_lettered"
    assert calls["n"] == 1
    assert len(engine.dead_letters) == 1


def test_webhook_verifier_rejects_expired_and_bad_signature():
    now_t = [1020.0]
    v = WebhookVerifier(secret="top-secret", tolerance_seconds=60, clock=lambda: now_t[0])
    body = b'{"event":"sync"}'
    hdr = sign_payload("top-secret", body, timestamp=1000)
    v.verify(body, hdr)
    now_t[0] = 2000.0
    with pytest.raises(SignatureError):
        v.verify(body, hdr)
    now_t[0] = 1020.0
    with pytest.raises(SignatureError):
        v.verify(b'{"event":"tampered"}', hdr)


def test_content_hash_is_key_order_independent():
    assert content_hash({"a": 1, "b": 2}) == content_hash({"b": 2, "a": 1})


def test_reconcile_all_handles_empty_inputs():
    actions = reconcile_all({}, {}, [])
    assert actions == []


def test_demo_and_markdown_and_cli(capsys):
    report = run_demo()
    md = to_markdown(report)
    assert len(md) > 50
    rc = cli_main([])
    assert rc == 0
    assert len(capsys.readouterr().out.strip()) > 0
