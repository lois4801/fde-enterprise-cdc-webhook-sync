# ADR-0001: Verify Webhook Authenticity with HMAC-SHA256 and a Timestamp Tolerance Window

- **Status:** Accepted
- **Date:** 2026-12-31
- **Deciders:** Forward Deployed Engineering (FDE) integration team

## Context

Enterprise Customer Relationship Management (CRM) and Enterprise Resource Planning (ERP) systems push change events to an integration endpoint over the public internet. Anyone who discovers the endpoint Uniform Resource Locator (URL) could post forged events, and a captured legitimate request could be replayed later.

## Decision

Every inbound webhook must carry a signature header of the form `t=<unix seconds>,v1=<hex digest>`, where the digest is a Hash-based Message Authentication Code using SHA-256 (HMAC-SHA256) over `"<timestamp>." + raw_body`.

- Compare digests with a constant-time comparison (`hmac.compare_digest`).
- Reject requests whose timestamp is more than 300 seconds away from server time.
- Support a `previous_secret` so customers can rotate secrets without downtime: both the new and previous secrets are accepted during the rotation window.

## Consequences

- Forged or modified payloads are rejected before parsing.
- Replayed requests outside the tolerance window are rejected.
- Senders must keep clocks reasonably synchronized (Network Time Protocol (NTP)).
- Signature verification happens on the raw bytes, so middleware must not re-serialize the body before verification.

## Alternatives Considered

- **Mutual Transport Layer Security (mTLS):** strong, but many Software-as-a-Service (SaaS) webhook senders cannot present client certificates.
- **Static shared token in a header:** simple, but does not bind the token to the body and offers no replay protection.
- **Asymmetric signatures:** attractive for multi-tenant key distribution, but heavier for customers to operate; can be added later as an additional scheme.
