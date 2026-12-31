"""Schema-drift adapter registry: field renames, type coercion, default backfill, and
unknown-field quarantine for Change-Data-Capture (CDC) events."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


class SchemaDriftError(ValueError):
    """Raised when an event cannot be adapted to the canonical schema."""


def _to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str) and value.strip().lower() in {"true", "t", "yes", "y", "1"}:
        return True
    if isinstance(value, str) and value.strip().lower() in {"false", "f", "no", "n", "0"}:
        return False
    raise SchemaDriftError(f"cannot coerce {value!r} to boolean")


COERCERS: dict[str, Callable[[Any], Any]] = {
    "string": lambda v: v if isinstance(v, str) else str(v),
    "integer": lambda v: int(str(v).strip()) if not isinstance(v, bool) else int(v),
    "number": lambda v: float(v),
    "boolean": _to_bool,
}


@dataclass
class FieldRule:
    canonical: str
    sources: tuple[str, ...]  # accepted source names, newest first; supports renames across versions
    type: str = "string"
    required: bool = False
    default: Any = None


@dataclass
class AdaptResult:
    record: dict[str, Any]
    applied: list[str] = field(default_factory=list)
    unknown_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class SchemaAdapter:
    source_system: str
    version: str
    rules: list[FieldRule]
    keep_unknown: bool = True

    def adapt(self, payload: dict[str, Any]) -> AdaptResult:
        record: dict[str, Any] = {}
        applied: list[str] = []
        consumed: set[str] = set()
        for rule in self.rules:
            found = next((s for s in rule.sources if s in payload and payload[s] is not None), None)
            if found is None:
                if rule.required and rule.default is None:
                    raise SchemaDriftError(f"missing required field '{rule.canonical}' (accepted names: {list(rule.sources)})")
                record[rule.canonical] = rule.default
                applied.append(f"default_backfill:{rule.canonical}")
                continue
            consumed.add(found)
            if found != rule.canonical:
                applied.append(f"rename:{found}->{rule.canonical}")
            raw = payload[found]
            try:
                coerced = COERCERS[rule.type](raw)
            except (TypeError, ValueError) as exc:
                if isinstance(exc, SchemaDriftError):
                    raise
                raise SchemaDriftError(f"cannot coerce field '{found}' value {raw!r} to {rule.type}") from None
            if type(coerced) is not type(raw):
                applied.append(f"coerce:{rule.canonical}->{rule.type}")
            record[rule.canonical] = coerced
        unknown = {k: v for k, v in payload.items() if k not in consumed}
        if unknown:
            applied.append("unknown_fields:" + ",".join(sorted(unknown)))
        return AdaptResult(record, applied, unknown if self.keep_unknown else {})


class AdapterRegistry:
    """Maps (source_system, schema_version) to an adapter, falling back to the latest version."""

    def __init__(self) -> None:
        self._adapters: dict[tuple[str, str], SchemaAdapter] = {}

    def register(self, adapter: SchemaAdapter) -> None:
        key = (adapter.source_system, adapter.version)
        if key in self._adapters:
            raise ValueError(f"adapter already registered for {key}")
        self._adapters[key] = adapter

    def resolve(self, source_system: str, version: str | None) -> SchemaAdapter:
        if version is not None and (source_system, version) in self._adapters:
            return self._adapters[source_system, version]
        versions = sorted(v for (s, v) in self._adapters if s == source_system)
        if not versions:
            raise SchemaDriftError(f"no adapter registered for source system '{source_system}'")
        return self._adapters[source_system, versions[-1]]

    def versions(self, source_system: str) -> list[str]:
        return sorted(v for (s, v) in self._adapters if s == source_system)
