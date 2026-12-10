# Design: delegation is per project, and flows from folk

**Status:** implemented 2026-12-10. `dreamkit/delegation.py` (request, entity cap, effective result); `preflight.check_delegation` (also run inline by `render.py`); `status.py` (gate label, `--json` `delegation`); `Gate.delegated`; `folkref.folk_collection_for`; tests in `tests/test_delegation.py`. The open question on placement is settled: `state.yaml`. Requires a folk that emits `delegation` (folk's `docs/design/delegation.md`). An older folk, or a ref that does not resolve, counts as human.
**Supersedes, once built:** the collection-level `policy.gate: self` in
`schemas/README.md` "Who may write the gate".
**Companion:** [`folk-integration.md`](folk-integration.md).

## Why the collection is the wrong level

`policy.gate: self` was set per collection because the first case was a
whole collection of adaptations (`books`). That broke as soon as originals and
adaptations started sharing one collection (`personal`, 2026-12-10): a
collection-wide waiver would cover every project in it, or none. Collections
are about **visibility** (where a repo may be cloned). How much an agent may
decide on its own is a separate question, and it varies by project.

## The rule

> How much an agent may approve is decided **per project**, and its ceiling is
> set by the **entities the project references**: a project can never delegate
> more than its most restrictive cast member or locus allows.

Fiction is permissive by nature: an agent may invent and define characters,
and approve the renders of them. Work about real people is restrictive: facts
about a real person are not an agent's to settle. Most of that difference
already lives in folk, not in the project.

## Two layers

**1. Project — `state.yaml` or `config.yaml`, a `delegation:` block.**
It names what an agent may do unattended, for example:

```yaml
delegation:
  gate: self            # may an agent write the gate? (default: human)
  cast_define: self     # may an agent create or define local cast? (default: human)
```

Absent means `human`; unknown values mean `human` (fail closed, same as
`policy.gate` today).

**2. Entity — folk, per person / locus.**
folk records how far work may go on each entity's own terms. It extends the
`likeness` idea that folk already has: a fictional character might allow full
agent authoring, while a real person allows none. When a project's cast
resolves, the effective delegation is the **minimum** of the project's request
and every referenced entity's allowance. A project cannot raise it.

Local cast (`cast/*.md`) belongs to the project and follows the project's own
setting. A `person:` ref follows folk.

## What it does not change

- The gate's mechanics: binding to a commit, and the STALE / UNPUSHED / BROKEN
  states.
- preflight's cost and safety checks, which run no matter who wrote the gate.
- `state.yaml` stays human-written unless the effective delegation says
  otherwise.

## Migration

- `ten-thousand-doors` lost its self-gate when it moved from `books` to
  `personal` (its gate now reads BROKEN, which is correct). Under this design
  it would get `delegation.gate: self` back per project, capped by its folk
  `characters` entries.
- `policy.gate` in COLLECTION.yaml becomes a deprecated alias, then is removed.

## Settled during implementation

- **An agent-written gate is marked `delegated: true`** in the gate block (literal `true` only). Without a mark preflight cannot tell who wrote a gate. With it, preflight refuses an agent gate whenever the effective delegation is not `gate: self`. A gate without the mark is a human's, as before.
- **`depict: none` refuses the render**, whoever approved it. That is the level's meaning in folk: "not even with a human's approval in the loop".
- **`cast_define` is reported, not enforced.** No toolkit code writes `cast/*.md`, so the skill states the rule. For `person:` refs, folk's own `folk define` enforces folk's `define`.
- **`policy.gate: self` is still read**, as a deprecated alias for the project key, and capped by folk all the same.
- **status resolves against folk only when it needs to**: when a project requests `gate: self` or carries a delegated gate. Everything else is human by default, with no subprocesses.

## Open questions (as written before implementation)

- Where the project block lives: `state.yaml` (human-owned, already about
  authority) or `config.yaml` (agent-editable). Leaning `state.yaml`, so an
  agent cannot widen its own delegation.
- The folk side is specified in folk's `docs/design/delegation.md` (proposed
  2026-12-10, revised after review). It defines three capabilities (`mint`,
  `define`, `depict`) at three levels (`none < human < agent`). folk emits them
  resolved in `folk render --format dream --json`. The project-side gate maps
  to `depict`, and local cast definition to `define`. Reference images stay
  under folk's separate `likeness` emission rule.
