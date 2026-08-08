# Schemas

Four files carry all workspace state. Everything else — frame counts, progress,
gate validity, sync health — is **derived** by `status.py` and never written down.

## The rule that makes sync safe

Every file is either machine-written or human-written, and never both:

| Written by | Files | Sync behaviour |
|---|---|---|
| machine | `renders/manifest.jsonl`, `jobs.jsonl`, `renders/MANIFEST.md` (generated) | auto-committed and pushed by the sync timer |
| human | `state.yaml`, `config.yaml`, `frames/*.md`, `cast/*.md`, `README.md`, `COLLECTION.yaml` | never auto-committed; surfaced as drift by `status.py` |

This split is why the timer can commit blindly without inventing commit messages
for creative work. It is enforced in `dreamkit/gitstate.py:is_machine_written`.

---

## `COLLECTION.yaml` — one per collection repo

```yaml
name: open
visibility: open              # open | private — anything unrecognised is treated as private
remote: git@example.com:you/dreams-open.git
policy:
  deliver_external: true      # may an agent send these outward (Telegram, etc.)?
  subagents: true             # may an agent spawn workers against this collection?
defaults:                     # inherited by every project in the collection
  comfyui: http://gpu-box.local:8188
  aspect_ratio: "21:9"
```

`status.py` shows only `visibility: open` collections unless given
`--collection <name>` or `--all`. That is the *second* layer of the privacy
boundary; the first is that private collections are cloned only on the render host and
the git server. A missing or unparseable `COLLECTION.yaml` means the directory
is not a collection and is skipped entirely.

## `state.yaml` — one per project, human-authored only

```yaml
title: Already Floating
phase: draft                  # draft | storyboard | test | final | shipped
status: active                # active | paused | abandoned | done

gate:                         # omit entirely until a human approves
  cleared_for: final          # the phase this approval unlocks
  approved_commit: a1b2c3d
  approved_by: alex
  approved_at: 2026-08-08
  note: keyframes locked; audio bed confirmed
```

### Gate semantics

The gate is the answer to "is this safe to spend hours of GPU on". It is bound
to a commit, so it invalidates itself when the work changes. `status.py` reports
one of:

| State | Meaning |
|---|---|
| `— not gated` | no `gate:` block — nothing is cleared |
| `OK cleared for: <phase>` | approved, unchanged, and on the remote |
| `STALE (n text edits since)` | gated text changed after approval — re-approve |
| `UNPUSHED` | the approved commit never reached the remote |
| `BROKEN` | the approved commit does not exist in this repo |

Staleness covers `frames/`, `cast/`, `config.yaml`, `README.md`
(`dreamkit/project.py:GATED_TEXT`) — both committed changes since the approved
commit *and* uncommitted edits sitting in the working tree. A manifest commit
landing after approval does **not** knock the gate over, which is what makes the
gate usable during an active render session.

`UNPUSHED` is deliberate: a gate naming a commit no other machine can see is not
a real gate. It ties readiness to sync actually working.

### Who may write the gate

By default, a human, always. For most work the human is the authority on the
content (a person, a place, a relationship), so approval is a correctness check
as much as a cost one. An agent writes a gate only when the project's
**effective delegation** says `gate: self`.

A project asks for delegation in its own `state.yaml` (human-owned; an agent
never adds or widens this block):

```yaml
delegation:
  gate: self          # an agent may write the gate (default: human)
  cast_define: self   # an agent may define local cast/*.md (default: human)
gate:
  ...
  delegated: true     # set by the agent that wrote this gate
```

The request is capped by folk. It holds only if every `person:`/`locus:` the
project references resolves `depict: agent`; one entity at `depict: human`
means a human approves, and an entity at `depict: none` may not be rendered at
all. Anything other than `self` means `human`, so a typo fails closed. With no
folk-backed cast there is nothing to cap the request, so the project's own
setting stands.

An agent that writes a gate under delegation sets `delegated: true` and names
itself in `approved_by`, not a human. The gate still binds to a commit and goes
`STALE`, `UNPUSHED` or `BROKEN` exactly as before. `preflight.py` refuses a
`delegated: true` gate whenever the effective delegation is not `gate self`.

Delegation covers who approves, not what is checked. Free memory, the ComfyUI
version, an idle queue and full-size model files are verified on every run
whoever wrote the gate.

`COLLECTION.yaml`'s `policy.gate: self` is a deprecated alias for the project
key and is capped by folk the same way. Design notes:
[`../docs/design/per-project-delegation.md`](../docs/design/per-project-delegation.md).

## `renders/manifest.jsonl` — one per project, append-only

One JSON object per line. Never rewritten in place; new facts are appended.

```json
{"ts":"2026-08-08T14:01:00Z","slug":"shot-01","phase":"test","engine":"comfyui",
 "model":"minimax_h3_fl2va","seed":284719,"steps":20,"width":864,"height":480,
 "length":124,"variant":null,"kind":"video","prompt_sha":"a1b2c3d",
 "prompt_id":"e5f6…","duration_s":2918,"path":"renders/shot-01/….mp4",
 "bytes":18211234,"status":"complete","rating":null,"source":"render_batch"}
```

| Field | Notes |
|---|---|
| `slug` | frame/shot identifier; joins to `frames/<slug>.md` |
| `status` | `complete` \| `failed` \| `missing` \| `superseded` |
| `rating` | `null` \| `star` \| `reject` |
| `prompt_sha` | git blob hash of the compiled prompt — the reproducibility anchor |
| `kind` | `image` \| `video` \| `audio` \| `other` |
| `variant` | `A`/`B`/`C` when a render is one of a variant set, else `null` |
| `description` | why this variant exists, when a generator stated a rationale |
| `source` | who wrote the row (`render.py`, `reconcile`, `migrated:MANIFEST.md`, `disk-scan`) |

`prompt_sha` is what `git hash-object <prompt file>` prints, not a commit id:
it identifies the exact bytes submitted, and it exists before the prompt is
committed. When a row is recovered by `--reconcile` there is no file to hash, so
it is the same hash over the graph the server reports having run.

`width`/`height`/`seed`/`steps`/`length` are read back out of the submitted
workflow rather than carried alongside it, so the row describes the graph that
ran even if a prompt file was hand-edited.

`width`/`height`/`length`/`duration_s` may be `null` for migrated rows — the
prose manifest never recorded them.

## `jobs.jsonl` — one per collection, append-only

Per collection, never per workspace: a shared ledger would leak private project
names into an open context.

```json
{"ts":"2026-08-08T14:01:00Z","prompt_id":"e5f6…","project":"h3-first-light",
 "slug":"shot-01","phase":"test","model":"minimax_h3_fl2va","status":"running",
 "submitted":"2026-08-08T14:01:00Z","expected_s":2940,"finished":null,"error":null}
```

`status` is `queued` | `running` | `complete` | `failed` | `cancelled`. State
changes are **appended**, not edited — the last record for a `prompt_id` wins,
merged over earlier ones. Append-only is what lets the render host and a laptop both
write without conflicts.

This ledger is how a session tomorrow finds out what a session today started.
ComfyUI's own `/history` is ephemeral and machine-local; the ledger is not.

### Write ordering

`render.py` appends the `queued` row **the moment ComfyUI returns a prompt_id**,
before it waits for anything. That ordering is the whole point: a render that
dies — OOM, power cut, killed watcher — has already been written down. Nothing
about a job is recorded only in the poller's memory.

It follows that an active row does not prove a job is alive, only that nothing
has closed it. Two readers handle that, and both are needed:

- `status.py` cross-checks active rows against the live queue, and says
  `(not confirmed — ComfyUI unreachable)` rather than guessing;
- `render.py --reconcile` settles them for good: finished jobs are closed from
  `/history` (downloading outputs the crashed run never collected), and jobs the
  server has never heard of and has not queued become `cancelled`.

Optional fields a row may also carry: `duration_s`, `files`, `prompt_sha`,
`note` (why a watcher stopped watching), and `preflight: overridden` when a run
was launched past a failing check.
