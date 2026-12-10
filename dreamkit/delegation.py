"""Per-project delegation, capped by folk (docs/design/per-project-delegation.md).

How much an agent may decide on its own is set **per project**, in
``state.yaml``'s ``delegation:`` block. It is human-owned, so an agent cannot
widen its own delegation. The ceiling comes from the **entities the project
references**: folk states each one's delegation (its
``docs/design/delegation.md``), and this module takes the minimum. The project
can only tighten what folk allows, never loosen it.

    delegation:
      gate: self          # may an agent write the gate?            (default human)
      cast_define: self   # may an agent create/define local cast?  (default human)

Project levels are ``self`` and ``human``. Absent or unknown means ``human``
(fail closed). Mapping onto folk's capabilities (``none < human < agent``):

  gate         -> folk ``depict``. Effective ``self`` only when every
                  referenced entity resolves ``depict: agent``.
  cast_define  -> local ``cast/*.md`` follows the project alone (it belongs to
                  the project); a ``person:`` ref follows folk's ``define``,
                  reported per entity.

An entity whose ``depict`` is ``none`` must not be rendered at all, even with
a human's approval. That is reported as ``forbidden``, and preflight refuses.

A folk ref that does not resolve, or a folk too old to emit ``delegation``,
counts as ``human`` across the board: it never grants, and it never forbids
what a human approved.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import folkref, frames

SELF = "self"
HUMAN = "human"
PROJECT_LEVELS = (SELF, HUMAN)

# Project key -> the folk capability that caps it.
CAPS = {"gate": "depict", "cast_define": "define"}

FOLK_AGENT = "agent"
FOLK_NONE = "none"
FOLK_HUMAN = "human"
FOLK_CAPABILITIES = ("mint", "define", "depict")


@dataclass
class Entity:
    ref: str
    levels: dict = field(default_factory=dict)   # mint/define/depict
    basis: str = ""
    error: str = ""


@dataclass
class Delegation:
    request: dict = field(default_factory=dict)      # gate / cast_define as asked
    gate: str = HUMAN                                 # effective
    cast_define: str = HUMAN                          # effective, for local cast
    entities: list[Entity] = field(default_factory=list)
    limits: list[str] = field(default_factory=list)   # why gate is not self
    forbidden: list[str] = field(default_factory=list)  # refs with depict: none
    notes: list[str] = field(default_factory=list)

    @property
    def errors(self) -> list[str]:
        return [f"{e.ref}: {e.error}" for e in self.entities if e.error]

    def describe(self) -> str:
        parts = [f"gate {self.gate}", f"cast_define {self.cast_define}"]
        if self.request.get("gate") == SELF and self.gate != SELF:
            parts[0] += " (self requested; capped by " + ", ".join(self.limits) + ")"
        if self.forbidden:
            parts.append("FORBIDDEN: " + ", ".join(self.forbidden) + " (depict: none)")
        return "; ".join(parts)

    def as_dict(self) -> dict:
        return {
            "request": self.request,
            "gate": self.gate,
            "cast_define": self.cast_define,
            "entities": [
                {"ref": e.ref, **e.levels, **({"basis": e.basis} if e.basis else {}),
                 **({"error": e.error} if e.error else {})}
                for e in self.entities
            ],
            "limits": self.limits,
            "forbidden": self.forbidden,
            "notes": self.notes,
        }


def request(raw: object, collection_policy: dict | None = None) -> tuple[dict, list[str]]:
    """The project's own request, from state.yaml's ``delegation:`` block.

    Returns (request, notes). ``collection_policy`` is COLLECTION.yaml's
    ``policy``: its ``gate: self`` is honored as a **deprecated** alias for
    a project's ``delegation.gate: self`` when the project says nothing
    itself. It is still capped by folk.
    """
    notes: list[str] = []
    block = raw if isinstance(raw, dict) else {}
    if raw is not None and not isinstance(raw, dict):
        notes.append("delegation: expected a mapping; everything is human")
    req = {}
    for key in CAPS:
        value = block.get(key)
        if value is None:
            req[key] = HUMAN
        elif value in PROJECT_LEVELS:
            req[key] = value
        else:
            notes.append(f"delegation.{key}: unknown value {value!r}; treated as human")
            req[key] = HUMAN
    for key in block:
        if key not in CAPS:
            notes.append(f"delegation: unknown key {key!r} (known: {', '.join(CAPS)})")
    if "gate" not in block and (collection_policy or {}).get("gate") == SELF:
        req["gate"] = SELF
        notes.append("collection policy.gate: self is deprecated; set delegation.gate in this project's state.yaml")
    return req, notes


def referenced(project_path: Path, config: dict) -> list[str]:
    """Every folk ref a project uses, sorted: ``person:`` cast entries in any
    frame, and the ``locus`` of any frame or of config.yaml."""
    refs: set[str] = set()

    def add_locus(value):
        if value:
            value = str(value)
            refs.add(value if value.startswith("locus:") else f"locus:{value}")

    add_locus(config.get("locus"))
    frames_dir = project_path / "frames"
    if frames_dir.is_dir():
        for path in sorted(frames_dir.glob("*.md")):
            front, _ = frames.parse_md(path)
            for name in front.get("cast") or []:
                if str(name).startswith("person:"):
                    refs.add(str(name))
            add_locus(front.get("locus"))
    return sorted(refs)


def _entity(ref: str, folk_collection: str, resolver: Callable) -> Entity:
    try:
        data = resolver(ref, collection=folk_collection)
    except Exception as exc:  # noqa: BLE001 -- any failure fails closed
        return Entity(ref, {c: FOLK_HUMAN for c in FOLK_CAPABILITIES}, error=str(exc))
    raw = data.get("delegation") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        return Entity(ref, {c: FOLK_HUMAN for c in FOLK_CAPABILITIES},
                      error="folk emitted no delegation (folk too old?); treated as human")
    levels = {}
    for cap in FOLK_CAPABILITIES:
        value = raw.get(cap)
        levels[cap] = value if value in (FOLK_NONE, FOLK_HUMAN, FOLK_AGENT) else FOLK_HUMAN
    return Entity(ref, levels, basis=str(raw.get("basis") or ""))


def resolve(project_path: Path, collection: str, state_delegation: object,
            collection_policy: dict | None = None, config: dict | None = None,
            resolver: Callable = folkref.resolve) -> Delegation:
    """Effective delegation for one project: its request, capped by every
    referenced folk entity. ``resolver`` is injectable for tests."""
    config = frames.load_config(project_path) if config is None else config
    req, notes = request(state_delegation, collection_policy)
    out = Delegation(request=req, notes=notes)
    folk_collection = folkref.folk_collection_for(collection, config)
    out.entities = [_entity(ref, folk_collection, resolver)
                    for ref in referenced(project_path, config)]

    out.forbidden = [e.ref for e in out.entities if e.levels["depict"] == FOLK_NONE]
    if req["gate"] == SELF:
        out.limits = [f"{e.ref} depict: {e.levels['depict']}"
                      for e in out.entities if e.levels["depict"] != FOLK_AGENT]
        out.gate = SELF if not out.limits else HUMAN
    out.cast_define = req["cast_define"]
    return out
