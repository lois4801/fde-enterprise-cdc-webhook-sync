"""Hash-based Message Authentication Code with SHA-256 (HMAC-SHA256) webhook signature
verification with replay-window protection."""

from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass


class SignatureError(ValueError):
    """Raised when a webhook signature is missing, malformed, stale, or invalid."""


def sign_payload(secret: str, body: bytes, timestamp: int) -> str:
    """Produce the signature header value: t=<unix seconds>,v1=<hex digest>."""
    signed = f"{timestamp}.".encode("utf-8") + body
    digest = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def parse_signature_header(header: str | None) -> tuple[int, list[str]]:
    if not header:
        raise SignatureError("missing signature header")
    timestamp: int | None = None
    signatures: list[str] = []
    for part in header.split(","):
        key, _, value = part.strip().partition("=")
        if key == "t":
            try:
                timestamp = int(value)
            except ValueError:
                raise SignatureError("malformed timestamp") from None
        elif key == "v1" and value:
            signatures.append(value.lower())
    if timestamp is None or not signatures:
        raise SignatureError("signature header must contain t= and v1=")
    return timestamp, signatures


@dataclass
class WebhookVerifier:
    secret: str
    tolerance_seconds: int = 300
    clock: callable = time.time
    previous_secret: str | None = None  # accepted during secret rotation

    def verify(self, body: bytes, header: str | None) -> int:
        timestamp, signatures = parse_signature_header(header)
        now = int(self.clock())
        if abs(now - timestamp) > self.tolerance_seconds:
            raise SignatureError("signature timestamp outside tolerance window (possible replay)")
        signed = f"{timestamp}.".encode("utf-8") + body
        secrets = [self.secret] + ([self.previous_secret] if self.previous_secret else [])
        for secret in secrets:
            expected = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
            for candidate in signatures:
                if hmac.compare_digest(expected, candidate):
                    return timestamp
        raise SignatureError("signature mismatch")
