"""Idempotency-key deduplication store with time-to-live (TTL) expiry."""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from typing import Any


class IdempotencyConflict(ValueError):
    """Same idempotency key reused with a different payload."""


@dataclass
class _Entry:
    payload_sha256: str
    stored_at: float
    result: Any = None
    completed: bool = False


@dataclass
class IdempotencyStore:
    ttl_seconds: float = 86_400.0
    clock: callable = time.time
    _entries: dict[str, _Entry] = field(default_factory=dict)
    duplicates_blocked: int = 0

    @staticmethod
    def fingerprint(body: bytes) -> str:
        return hashlib.sha256(body).hexdigest()

    def _purge(self) -> None:
        now = self.clock()
        expired = [k for k, e in self._entries.items() if now - e.stored_at > self.ttl_seconds]
        for k in expired:
            del self._entries[k]

    def begin(self, key: str, body: bytes) -> bool:
        """Return True if this is the first time the key is seen; False if it is a duplicate."""
        if not key:
            raise ValueError("idempotency key must be non-empty")
        self._purge()
        digest = self.fingerprint(body)
        entry = self._entries.get(key)
        if entry is None:
            self._entries[key] = _Entry(digest, self.clock())
            return True
        if entry.payload_sha256 != digest:
            raise IdempotencyConflict(f"idempotency key '{key}' reused with a different payload")
        self.duplicates_blocked += 1
        return False

    def complete(self, key: str, result: Any) -> None:
        entry = self._entries[key]
        entry.result = result
        entry.completed = True

    def result_for(self, key: str) -> Any:
        entry = self._entries.get(key)
        return None if entry is None else entry.result

    def __len__(self) -> int:
        self._purge()
        return len(self._entries)
