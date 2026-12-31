"""Dead-Letter Queue (DLQ) with bounded exponential backoff and replay."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


def backoff_delay(attempt: int, base_seconds: float = 1.0, factor: float = 2.0, max_seconds: float = 60.0) -> float:
    """Delay before retry number `attempt` (1-based), capped at max_seconds."""
    if attempt < 1:
        raise ValueError("attempt must be >= 1")
    return min(max_seconds, base_seconds * (factor ** (attempt - 1)))


class RetryableError(Exception):
    """Transient failure that should be retried."""


class PermanentError(Exception):
    """Non-retryable failure that goes straight to the Dead-Letter Queue (DLQ)."""


@dataclass
class DeadLetter:
    event_id: str
    payload: dict[str, Any]
    reason: str
    attempts: int
    replay_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {"event_id": self.event_id, "reason": self.reason, "attempts": self.attempts, "replay_count": self.replay_count}


@dataclass
class RetryPolicy:
    max_attempts: int = 4
    base_seconds: float = 1.0
    factor: float = 2.0
    max_seconds: float = 30.0


@dataclass
class DeliveryEngine:
    policy: RetryPolicy = field(default_factory=RetryPolicy)
    dead_letters: list[DeadLetter] = field(default_factory=list)
    retry_schedule: list[dict[str, Any]] = field(default_factory=list)

    def deliver(self, event_id: str, payload: dict[str, Any], handler: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
        attempts = 0
        last_reason = ""
        while attempts < self.policy.max_attempts:
            attempts += 1
            try:
                result = handler(payload)
                return {"event_id": event_id, "status": "delivered", "attempts": attempts, "result": result}
            except PermanentError as exc:
                last_reason = f"permanent: {exc}"
                break
            except RetryableError as exc:
                last_reason = f"retryable: {exc}"
                if attempts < self.policy.max_attempts:
                    self.retry_schedule.append({
                        "event_id": event_id,
                        "attempt": attempts,
                        "delay_seconds": backoff_delay(attempts, self.policy.base_seconds, self.policy.factor, self.policy.max_seconds),
                    })
        letter = DeadLetter(event_id, dict(payload), last_reason, attempts)
        self.dead_letters.append(letter)
        return {"event_id": event_id, "status": "dead_lettered", "attempts": attempts, "reason": last_reason}

    def replay(self, handler: Callable[[dict[str, Any]], Any], event_ids: list[str] | None = None) -> dict[str, Any]:
        """Replay dead letters after the downstream issue is fixed. Successful replays leave the DLQ."""
        replayed, still_failed = [], []
        remaining: list[DeadLetter] = []
        for letter in self.dead_letters:
            if event_ids is not None and letter.event_id not in event_ids:
                remaining.append(letter)
                continue
            letter.replay_count += 1
            try:
                handler(letter.payload)
                replayed.append(letter.event_id)
            except (RetryableError, PermanentError) as exc:
                letter.reason = f"replay failed: {exc}"
                still_failed.append(letter.event_id)
                remaining.append(letter)
        self.dead_letters = remaining
        return {"replayed": replayed, "still_failed": still_failed, "dlq_depth": len(self.dead_letters)}
