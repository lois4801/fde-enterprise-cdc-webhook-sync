"""Bidirectional Customer Relationship Management (CRM) / Enterprise Resource Planning (ERP)
record sync reconciler with loop prevention via content hashes."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

SYNC_FIELDS = ("name", "email", "status", "credit_limit")


def content_hash(record: dict[str, Any]) -> str:
    canonical = {k: record.get(k) for k in SYNC_FIELDS}
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, default=str).encode("utf-8")).hexdigest()


@dataclass
class SyncAction:
    record_id: str
    action: str  # create_in_erp | create_in_crm | update_erp | update_crm | conflict_manual_review | noop
    winner: str | None = None
    reason: str = ""
    fields: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"record_id": self.record_id, "action": self.action, "winner": self.winner,
                "reason": self.reason, "fields": dict(self.fields)}


def reconcile_record(crm: dict[str, Any] | None, erp: dict[str, Any] | None, link: dict[str, Any] | None) -> SyncAction:
    """Decide how to synchronize one logical record.

    `link` stores the content hashes observed at the last successful sync for each side, which
    lets the reconciler tell which side changed and prevents echo loops."""
    record_id = (crm or erp or {}).get("id", "")
    if crm is None and erp is None:
        raise ValueError("at least one side must exist")
    if erp is None:
        return SyncAction(record_id, "create_in_erp", "crm", "record exists only in CRM", {k: crm.get(k) for k in SYNC_FIELDS})
    if crm is None:
        return SyncAction(record_id, "create_in_crm", "erp", "record exists only in ERP", {k: erp.get(k) for k in SYNC_FIELDS})

    crm_hash, erp_hash = content_hash(crm), content_hash(erp)
    if crm_hash == erp_hash:
        return SyncAction(record_id, "noop", None, "both sides already identical")

    last_crm = (link or {}).get("crm_hash")
    last_erp = (link or {}).get("erp_hash")
    crm_changed = last_crm is None or crm_hash != last_crm
    erp_changed = last_erp is None or erp_hash != last_erp

    if crm_changed and not erp_changed:
        return SyncAction(record_id, "update_erp", "crm", "only CRM changed since last sync", {k: crm.get(k) for k in SYNC_FIELDS})
    if erp_changed and not crm_changed:
        return SyncAction(record_id, "update_crm", "erp", "only ERP changed since last sync", {k: erp.get(k) for k in SYNC_FIELDS})

    crm_ts, erp_ts = float(crm.get("updated_at", 0)), float(erp.get("updated_at", 0))
    if crm_ts == erp_ts:
        return SyncAction(record_id, "conflict_manual_review", None, "both sides changed with identical timestamps")
    winner = "crm" if crm_ts > erp_ts else "erp"
    source = crm if winner == "crm" else erp
    action = "update_erp" if winner == "crm" else "update_crm"
    return SyncAction(record_id, action, winner, "both sides changed; last-writer-wins by updated_at",
                      {k: source.get(k) for k in SYNC_FIELDS})


def reconcile_all(crm_records: list[dict[str, Any]], erp_records: list[dict[str, Any]],
                  links: dict[str, dict[str, Any]] | None = None) -> list[SyncAction]:
    links = links or {}
    crm_by_id = {r["id"]: r for r in crm_records}
    erp_by_id = {r["id"]: r for r in erp_records}
    actions = []
    for record_id in sorted(set(crm_by_id) | set(erp_by_id)):
        actions.append(reconcile_record(crm_by_id.get(record_id), erp_by_id.get(record_id), links.get(record_id)))
    return actions


def apply_actions(crm_records: list[dict[str, Any]], erp_records: list[dict[str, Any]],
                  actions: list[SyncAction]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, dict[str, str]]]:
    crm_by_id = {r["id"]: dict(r) for r in crm_records}
    erp_by_id = {r["id"]: dict(r) for r in erp_records}
    for action in actions:
        if action.action == "create_in_erp":
            erp_by_id[action.record_id] = {"id": action.record_id, **action.fields, "updated_at": crm_by_id[action.record_id].get("updated_at", 0)}
        elif action.action == "create_in_crm":
            crm_by_id[action.record_id] = {"id": action.record_id, **action.fields, "updated_at": erp_by_id[action.record_id].get("updated_at", 0)}
        elif action.action == "update_erp":
            erp_by_id[action.record_id].update(action.fields)
        elif action.action == "update_crm":
            crm_by_id[action.record_id].update(action.fields)
    links = {}
    for record_id in set(crm_by_id) & set(erp_by_id):
        links[record_id] = {"crm_hash": content_hash(crm_by_id[record_id]), "erp_hash": content_hash(erp_by_id[record_id])}
    return ([crm_by_id[k] for k in sorted(crm_by_id)], [erp_by_id[k] for k in sorted(erp_by_id)], links)
