
import pytest

from fde_enterprise_cdc_webhook_sync.schema_adapter import AdapterRegistry, FieldRule, SchemaAdapter, SchemaDriftError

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
from fde_enterprise_cdc_webhook_sync.idempotency import IdempotencyConflict, IdempotencyStore
from fde_enterprise_cdc_webhook_sync.schema_adapter import AdapterRegistry, FieldRule, SchemaAdapter, SchemaDriftError
from fde_enterprise_cdc_webhook_sync.webhook import SignatureError, WebhookVerifier, parse_signature_header, sign_payload

NOW = 1_767_200_000


def test_valid_signature_accepted():
    body = b'{"a":1}'
    verifier = WebhookVerifier(SECRET, clock=lambda: NOW)
    assert verifier.verify(body, sign_payload(SECRET, body, NOW)) == NOW


def test_tampered_body_or_wrong_secret_rejected():
    body = b'{"a":1}'
    header = sign_payload(SECRET, body, NOW)
    verifier = WebhookVerifier(SECRET, clock=lambda: NOW)
    with pytest.raises(SignatureError, match="mismatch"):
        verifier.verify(b'{"a":2}', header)
    with pytest.raises(SignatureError):
        WebhookVerifier("another-secret", clock=lambda: NOW).verify(body, header)


def test_stale_timestamp_and_malformed_headers_rejected():
    body = b"{}"
    verifier = WebhookVerifier(SECRET, tolerance_seconds=300, clock=lambda: NOW)
    with pytest.raises(SignatureError, match="tolerance"):
        verifier.verify(body, sign_payload(SECRET, body, NOW - 301))
    for bad in (None, "", "v1=abc", "t=notanumber,v1=abc", "t=123"):
        with pytest.raises(SignatureError):
            parse_signature_header(bad)


def test_secret_rotation_accepts_previous_secret():
    body = b"{}"
    verifier = WebhookVerifier("new-secret", previous_secret="old-secret", clock=lambda: NOW)
    assert verifier.verify(body, sign_payload("old-secret", body, NOW)) == NOW


def test_idempotency_deduplicates_and_detects_conflicts():
    store = IdempotencyStore()
    assert store.begin("k1", b"payload") is True
    assert store.begin("k1", b"payload") is False
    assert store.duplicates_blocked == 1
    with pytest.raises(IdempotencyConflict):
        store.begin("k1", b"different")
    with pytest.raises(ValueError):
        store.begin("", b"x")


def test_idempotency_ttl_expiry():
    now = {"t": 0.0}
    store = IdempotencyStore(ttl_seconds=10, clock=lambda: now["t"])
    assert store.begin("k", b"p") is True
    now["t"] = 5
    assert store.begin("k", b"p") is False
    now["t"] = 20
    assert store.begin("k", b"p") is True


def test_schema_adapter_rename_coerce_default_and_unknown():
    adapter = build_adapters().resolve("crm", "v2")
    result = adapter.adapt({"account_id": "A-1", "account_name": "Contoso", "creditLimit": "42", "partner_flag": "yes", "extra": 1})
    assert result.record["name"] == "Contoso"
    assert result.record["credit_limit"] == 42.0
    assert result.record["is_partner"] is True
    assert result.record["status"] == "active"
    assert "rename:account_name->name" in result.applied
    assert result.unknown_fields == {"extra": 1}


def test_schema_adapter_missing_required_and_registry_fallback():
    registry = build_adapters()
    with pytest.raises(SchemaDriftError):
        registry.resolve("crm", "v1").adapt({"account_id": "A-2"})
    assert registry.resolve("crm", "v99").version == "v2"
    with pytest.raises(SchemaDriftError):
        registry.resolve("unknown-system", None)
    with pytest.raises(SchemaDriftError):
        registry.resolve("crm", "v1").adapt({"account_id": "A", "name": "n", "credit_limit": "abc"})
    adapter = SchemaAdapter("x", "v1", [FieldRule("flag", ("flag",), "boolean")])
    with pytest.raises(SchemaDriftError):
        adapter.adapt({"flag": "maybe"})
