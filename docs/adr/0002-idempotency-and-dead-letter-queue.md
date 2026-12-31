# ADR-0002: Guarantee Exactly-Once Effects with Idempotency Keys and a Dead-Letter Queue

- **Status:** Accepted
- **Date:** 2026-12-31
- **Deciders:** Forward Deployed Engineering (FDE) integration team

## Context

Webhook senders retry deliveries when they do not receive a timely 2xx response, and Change-Data-Capture (CDC) streams can re-deliver events after consumer restarts. Downstream systems also have transient outages. Without protection, retries create duplicate records; without isolation, one poison event can block the whole stream.

## Decision

1. Require an idempotency key per event (the sender's event identifier). The Idempotency Store records the key plus a Secure Hash Algorithm 256-bit (SHA-256) fingerprint of the payload with a time-to-live (TTL), by default 24 hours.
   - First delivery: process.
   - Repeat delivery with the same payload: acknowledge and ignore.
   - Same key with a different payload: reject as a conflict and alert.
2. Retry transient downstream failures with bounded exponential backoff (base 1 second, factor 2, cap 30 seconds, at most 4 attempts).
3. Send events that exhaust retries, fail permanently, or fail schema adaptation to a Dead-Letter Queue (DLQ). Operators replay DLQ entries after the root cause is fixed.

## Consequences

- At-least-once delivery from senders becomes exactly-once effects downstream.
- Poison events are isolated instead of blocking healthy traffic.
- The idempotency store needs durable storage in production (for example PostgreSQL or Redis); the reference implementation uses an in-memory store for deterministic tests.

## Alternatives Considered

- **Deduplicate on payload hash only:** fails when two legitimate events carry identical payloads.
- **Infinite retries:** risks retry storms and hides persistent failures.
