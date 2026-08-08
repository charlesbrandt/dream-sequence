"""The per-collection job ledger.

One ``jobs.jsonl`` per collection, never one for the whole workspace -- a shared
ledger would leak private project names into an open context.

The file is append-only so two machines writing at once cannot conflict. State
changes are appended as new records; the last record for a ``prompt_id`` wins.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

ACTIVE = ("queued", "running")
TERMINAL = ("complete", "failed", "cancelled")


@dataclass
class Job:
    prompt_id: str = ""
    project: str = ""
    slug: str = ""
    phase: str = ""
    model: str = ""
    status: str = ""
    submitted: str = ""
    expected_s: int | None = None
    finished: str | None = None
    error: str | None = None
    raw: dict = field(default_factory=dict)

    @property
    def active(self) -> bool:
        return self.status in ACTIVE


def read_records(path: Path, errors: list[str] | None = None) -> list[dict]:
    """Every well-formed record in a JSONL ledger, in file order.

    The manifest is appended through this module too, but it tracks *artifacts*
    and has no prompt_id-per-row uniqueness -- one job that saves three files
    writes three rows. So it needs the raw sequence, not ``read``'s collapse.
    """
    errors = errors if errors is not None else []
    if not path.exists():
        return []

    records: list[dict] = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}:{n}: {exc.msg}")
            continue
        if not isinstance(rec, dict):
            errors.append(f"{path.name}:{n}: expected an object")
            continue
        records.append(rec)
    return records


def read(path: Path, errors: list[str] | None = None) -> list[Job]:
    """Latest record per prompt_id, in first-seen order."""
    errors = errors if errors is not None else []
    if not path.exists():
        return []

    order: list[str] = []
    latest: dict[str, Job] = {}
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}:{n}: {exc.msg}")
            continue
        if not isinstance(rec, dict):
            errors.append(f"{path.name}:{n}: expected an object")
            continue
        pid = str(rec.get("prompt_id") or "")
        if not pid:
            errors.append(f"{path.name}:{n}: missing prompt_id")
            continue
        if pid not in latest:
            order.append(pid)
        prev = latest.get(pid)
        merged = dict(prev.raw) if prev else {}
        merged.update(rec)
        latest[pid] = Job(
            prompt_id=pid,
            project=str(merged.get("project", "")),
            slug=str(merged.get("slug", "")),
            phase=str(merged.get("phase", "")),
            model=str(merged.get("model", "")),
            status=str(merged.get("status", "")),
            submitted=str(merged.get("submitted", "")),
            expected_s=merged.get("expected_s"),
            finished=merged.get("finished"),
            error=merged.get("error"),
            raw=merged,
        )
    return [latest[pid] for pid in order]


def append(path: Path, record: dict) -> None:
    """Append one record, stamping ``ts`` if the caller did not."""
    record.setdefault("ts", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
