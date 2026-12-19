"""Load ops-lite abnormal windows without reading evaluator files."""

import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from .adapters import file_hash
from .witnesses import valid_identifier


@dataclass(frozen=True)
class Record:
    source: str
    service: str
    trace: str | None
    span: str | None
    time_ns: int
    value: str  # message for logs, operation name for spans
    kind: str
    copies: tuple[int, ...]
    level: str | None = None
    status: str | None = None
    http_status: float | None = None
    duration: float | None = None
    parent: str | None = None

    @property
    def key(self):
        if self.trace and self.span:
            return self.service, self.trace, self.span
        return None


@dataclass(frozen=True)
class Case:
    incident: str
    system: str
    logs: tuple[Record, ...]
    spans: tuple[Record, ...]
    conflicts: frozenset
    candidates: tuple[str, ...]
    hashes: tuple[str, str]
    rejected: tuple[str, ...]


def canonical(value, aliases):
    name = value.strip() if isinstance(value, str) else ""
    target = aliases.get(name, name)
    if not valid_identifier(name) or not valid_identifier(target):
        raise ValueError("Invalid service or operation")
    if aliases.get(target, target) != target:
        raise ValueError("Alias chains must be flattened")
    return target


def identifier(value, width):
    if (
        isinstance(value, str)
        and re.fullmatch(rf"[0-9a-fA-F]{{{width}}}", value)
        and int(value, 16)
    ):
        return value.lower()
    return None


def _number(value):
    import math

    try:
        n = float(value)
    except (ValueError, TypeError):
        return None
    return n if math.isfinite(n) and n >= 0 else None


def _read(path, digest, is_span, services, operations, rejected):
    import pandas as pd

    frame = pd.read_parquet(path)
    field = "span_name" if is_span else "message"
    missing = {"trace_id", "span_id", "service_name", "time", field} - set(frame)
    if missing or not frame.columns.is_unique:
        raise ValueError(f"{path.name}: invalid columns, missing {sorted(missing)}")
    if not isinstance(frame.time.dtype, pd.DatetimeTZDtype) or frame.time.isna().any():
        raise ValueError("Expected timezone-aware, non-null timestamps")
    # Compare all raw columns before projecting. Keep physical row references.
    groups = {}
    for i, row in enumerate(frame.itertuples(index=False, name=None)):
        key = tuple(None if pd.isna(v) else v for v in row)
        groups.setdefault(key, []).append(i)
    for key, positions in groups.items():
        data = dict(zip(frame.columns, key))
        value = data[field]
        if value is not None and not isinstance(value, str):
            raise ValueError(f"Invalid {field}")
        raw = data["service_name"]
        if not isinstance(raw, str) or not valid_identifier(raw.strip()):
            rejected.extend(f"{path.name}#row={i}: invalid service" for i in positions)
            continue
        if is_span:
            value = (
                canonical(value, operations) if value and valid_identifier(value.strip()) else ""
            )
        yield Record(
            f"{path.name}@{digest}#row={positions[0]}",
            canonical(data["service_name"], services),
            identifier(data["trace_id"], 32),
            identifier(data["span_id"], 16),
            data["time"].value,
            value or "",
            data.get("attr.span_kind") or "",
            tuple(positions),
            data.get("level"),
            data.get("attr.status_code"),
            _number(data.get("attr.http.response.status_code")),
            _number(data.get("duration")),
            identifier(data.get("parent_span_id"), 16),
        )


def load_case(
    directory: Path, system: str, *, services=None, operations=None, topology=(), window="abnormal"
):
    """Use only the supplied incident directory and label-free topology."""
    directory = Path(directory)
    if not valid_identifier(directory.name) or not valid_identifier(system):
        raise ValueError("Incident and system required")
    services, operations = services or {}, operations or {}
    if window not in {"normal", "abnormal"}:
        raise ValueError("Unknown observation window")
    paths = [directory / f"{window}_{part}.parquet" for part in ("logs", "traces")]
    hashes = tuple(map(file_hash, paths))
    rejected = []
    logs, spans = (
        tuple(_read(path, digest, bool(i), services, operations, rejected))
        for i, (path, digest) in enumerate(zip(paths, hashes))
    )
    seen, conflicts = set(), set()
    for record in spans:
        if record.key:
            if record.key in seen:
                conflicts.add(record.key)
            seen.add(record.key)
    candidates = {r.service for r in (*logs, *spans)}
    candidates.update(canonical(s, services) for s in topology)
    return Case(
        sha256(directory.name.encode()).hexdigest(),
        system,
        logs,
        spans,
        frozenset(conflicts),
        tuple(sorted(candidates)),
        hashes,
        tuple(rejected),
    )
