# Design: characters and locations come from folk

**Status:** decided 2026-08-09. Built since: resolving `person:`/`locus:` refs at
compile time (`dreamkit/folkref.py`), `cast_checkpoints`, and per-project
delegation capped by folk (`per-project-delegation.md`). The gate question landed
first (`prompts/` added to `GATED_TEXT`). Anything below not in that list is
proposed.
**Companion:** [`collections-and-plugins.md`](collections-and-plugins.md) — the
shared collection concept these two projects both need.

## Decisions (2026-08-09)

1. **Gate: add `prompts/` to `GATED_TEXT`** (option 1). Landed in
   `toolkit/dreamkit/project.py`. The compiled prompt is the fully-resolved
   literal that gets submitted, so gating it covers every source regardless of
   where those sources live. A folk edit now shows up as an out-of-date prompt
   via `compile.py --check` — the honest guard the doc asked for.
2. **Archetypes stay local cast.** A figure that is archetypal, single-project,
   or deliberately non-person (the sleeper) lives in `<project>/cast/*.md` and
   never enters folk. Only identity-bearing, cross-work-reusable figures get a
   folk person file. The "novel rule" holds for the prose but not for the
   machinery: folk's identity/resolution/review stack is wasted on a stand-in
   that appears nowhere else.
3. **Create vs reference: both, in two places.** The local cast dir is the
   unvetted nursery — a drafting model may freely mint figures there. folk
   entities are reference-only: `person:`/`locus:` refs resolve from folk, and a
   figure graduates to a folk person file only by a human act (folk's existing
   propose → accept-with-diff model). "Reference only" was safe only because the
   nursery exists to hold the unvetted stuff.

   **Amended 2026-08-11: reference-only is a property of the collection, not of
   folk.** An agent may mint entities in a collection that is *entirely
   agent-generated* — `dreams` figures exist only because a model invented them,
   and making each one wait for review costs the continuity the entities are for.
   It may not mint in a collection that records real people, books, or personal
   notes; there, a manufactured entry is a falsified record. See
   "Who may mint an entity" below for the mechanism and its fail-closed default.
4. **No Locus overlay.** Loci stay pure folk; `config.yaml` already carries
   palette/aesthetic globally. Add an overlay only if a real need appears.
5. **New `dreams` folk collection** for original dream figures and loci — not
   scattered into `characters`. **Amended 2026-08-12:** superseded by "which
   folk collection" below — not one global `dreams` collection, but one per
   dreams collection, colocated and visibility-matched.
6. **Shared descriptor is JSON.** If folk gains `visibility`/`policy`, the
   shared descriptor format is JSON (folk is stdlib-only and its config is
   already JSON); see `collections-and-plugins.md`.

## The problem

`my-project/cast/sleeper.md` describes a person: build, wardrobe, hair,
posture, what they must not drift into, and a paragraph on who they are and what
they are for. It is a good file. It is also a second, worse implementation of
something folk already does properly.

folk owns people (`## Archetype`, `## Voice`, `## Associations`, `## Defining
moments`, tiered facts from a journal, a triple index, identity resolution
across collections) and places (a **Locus**: a person-shaped file plus
`## Genius Loci` — mood, rules, and voice *for the place itself*). Its first
invariant is that nothing is authoritative in two places.

Meanwhile dreams has **no concept of location at all**. Every frame of
`my-project` re-describes the same beach in prose, which is why the frames
drift against each other and why editing the setting means editing twelve files.

So: do not build a cast system. Borrow folk's, and add only the part folk has no
reason to care about.

## The split

| Question | Authority | Lives in |
|---|---|---|
| Who is this, across everything they appear in? | folk | person file |
| Where is this, and what is that place like? | folk | Locus file |
| How does this figure need to *look* to a picture-maker? | dreams | overlay |
| What are they doing in **this** shot? | dreams | frame frontmatter |

folk answers identity. dreams answers appearance-in-this-frame. The dividing
line is: **if it would still be true in a novel, it is folk's.** Wardrobe and
posture are folk's. "Resist drifting toward glamour", "weight this reference
image at 0.4" are rendering concerns and stay here.

## Proposed mechanism

### 1. Frames reference folk entities

```yaml
---
camera: wide, static, low to the sand
cast: [person:sleeper]        # was: [sleeper]
locus: locus:the-long-beach   # new — the setting, resolved from folk
---
```

Bare names stay valid and keep meaning "a local `cast/<name>.md`", so nothing
breaks on the day this lands.

### 2. Resolution goes through folk, not around it

Add a format to folk's existing deterministic renderer:

```bash
folk render --format dream person:sleeper -C dreams --json
folk render --format dream locus:the-long-beach -C dreams --json
```

`folk render` is already pure templating over the person file with no model call
and byte-identical output on unchanged input — exactly the properties a
reproducible compile needs. The `--format` slot is already designed for
extension (`card`/`yaml` currently fail cleanly).

**Recommended over the alternative** of teaching `dreamkit` to parse folk's
markdown itself: person-file parsing is folk's job, it has 110 tests over it,
and a second parser would drift the first time folk adds a section.

Coupling: shell out and read JSON (v1). folk is stdlib-only and its output is
deterministic, so a subprocess is cheap and keeps the repos independent.
`import folk` is possible later if the boundary proves stable — do not start
there.

### 3. Rendering-only facts stay here, as an overlay

`<project>/cast/<slug>.yaml`, keyed by folk slug:

```yaml
# person:sleeper — how this figure is rendered. Identity lives in folk.
negative_hints: [beautiful, glamorous, idealized, styled hair]
reference_weight: light          # IP-Adapter strength when refs exist
refs: [refs/posture-01.png]
```

Nothing in this file makes sense to folk, and nothing in the folk person file is
repeated here. If a field is ever wanted in both, it belongs in folk and gets
read from there.

## The sharpest problem: the gate stops covering the text

This is the part to get right, and it is worth deciding **before** writing code.

The gate in `state.yaml` is bound to a commit and goes stale when gated text
changes. `GATED_TEXT` is `frames/`, `cast/`, `config.yaml`, `README.md` — all
inside the dreams collection repo. Move cast text into folk and an edit over
there silently changes what a render produces **without touching anything the
gate watches**. An approval would survive a change to the thing it approved.

Three options, in order of preference:

1. **Add `prompts/` to `GATED_TEXT`.** The compiled prompt already contains the
   fully-resolved literal string, folk text included — so gating it covers every
   input regardless of where the input came from. It is also arguably more
   correct today: the gate should cover the bytes that will actually be
   submitted, not only their sources. One line in `dreamkit/project.py`, and it
   stales nothing right now because no gate currently exists.
2. Record the resolved folk text into a gated file (`cast/<slug>.resolved.md`)
   at compile time. More moving parts, same effect, but it puts a generated file
   in a human-owned directory and muddies the machine/human split.
3. Pin the folk commit in `config.yaml`. Precise, but adds a second approval
   surface a human has to maintain by hand.

Option 1 also makes `compile.py --check` the honest guard it is meant to be: a
folk edit shows up as an out-of-date prompt, which is exactly the signal wanted.

**Decided 2026-08-09: option 1, and landed.** `prompts/` is in `GATED_TEXT` in
`toolkit/dreamkit/project.py`; the gate now covers the bytes that will actually
be submitted. See the decisions block at the top of this doc.

## Which folk collection

**Decided 2026-08-09, amended 2026-08-12.** The 2026-08-09 decision was a
single new `dreams` collection for all original dream figures and loci, not
scattered into `characters`. That part still holds — these are not characters
from published media and not real people, so they never belong in
`characters`. What changed is the "single" part.

**Amended 2026-08-12: one folk collection per dreams collection, not one
shared collection.** Each dreams collection that needs folk-backed figures or
loci gets its own folk collection, colocated as a `folk/` directory at the top
of that collection's own repo, registered under a matching name
(`dreams-<collection-name>`, not the bare `dreams` used originally). Full
rationale and the naming convention live in
[`collections-and-plugins.md`](collections-and-plugins.md#naming-convention-one-repo-per-dreams-collection-one-folk-collection-per-repo) —
in short, a folk collection carries whichever repo's visibility and policy it
physically lives inside, so it must live inside the same collection that
references it, not a shared one that may be more or less restricted.

Practical effect: `open`'s folk collection is `dreams-open`, colocated at
`open/folk/`. A more restricted dreams collection gets its own,
`dreams-<that-name>`, colocated the same way inside its own repo. Neither
holds the other's entities.

Watch folk's rule that an entity spanning two collections gets **one canonical
person file plus a symlink**, never two files, and that `folk lookup "<name>"
--json` is the required identity check before minting any slug. If a dream ever
stages a real person or an existing character, that path is already defined.

**Decided 2026-08-17: `config.yaml`'s `folk_collection:` overrides the
`dreams-<name>` default.** The first real case of "an existing character"
arrived — a `books` dreams collection adapting a published novel, whose cast
already live in folk's `characters` collection (real books, agent may
reference, may not mint — see "Who may mint an entity" below). The
`dreams-<name>` default is for figures a model invents in that collection;
it was never meant to be the only option, just the only one built. A project
sets `folk_collection: characters` (or any other existing folk collection
name) in its own `config.yaml` when its cast are not dream-original figures;
absent, behavior is unchanged. Landed in `compile.py` and threaded through
`dreamkit/frames.py`/`folkref.py`'s existing `folk_collection` parameter —
no new plumbing, since the parameter was already caller-supplied.

**Extended 2026-12-26: `folk_collection:` also takes a list.** The first need
was a story whose birds live in one folk collection and whose other figures may
live in another. Each ref is looked up in every listed collection
(`dreamkit/folkref.py`). One hit is used. The same entity linked into two is
used with the lower of the two delegations. Two different entities under one
slug, or a collection that fails for any reason other than not having the ref,
stops the compile: the order of the list never decides who is rendered.

## Who may mint an entity

**Decided 2026-08-11.** The question is not "may an agent create a person file"
but "*in which collection*". Two collections, two answers:

| Collection | Contents | Agent may mint? |
|---|---|---|
| `dreams` | figures and loci a model invented | **yes** |
| `personal`, `characters`, `authors`, `musicians`, … | real people, and characters/authors from real books | **no** — reference and propose only |

The distinction that matters is **whether the collection records something that
exists independently of the agent.** A character from a novel has a right answer
an agent can get wrong, and a wrong entry is indistinguishable from a real one
once it is in the file — that is a falsified record, and it is exactly what
folk's propose → accept-with-diff flow protects. A dream figure has no
independent existence: the agent is the only author there is, and requiring
review to name a figure it just invented buys no accuracy while costing the
cross-project continuity the entity exists to provide.

### Mechanism

Mark it **on the collection, and fail closed.** A collection is agent-curated
only if it says so; every existing collection is therefore protected without
being touched.

Two options, in order of preference:

1. **A descriptor file in the collection root** — `COLLECTION.json`, per the
   JSON decision in [`collections-and-plugins.md`](collections-and-plugins.md):

   ```json
   {"name": "dreams", "curation": "agent"}
   ```

   Preferred because it keeps folk's rule that *no collection name ever appears
   in folk's source*: the policy travels with the collection rather than being
   enumerated centrally. It also matches what dreams collections already do with
   `COLLECTION.yaml`'s `policy:` block.
2. Extend `~/.config/folk/collections` from `{name: path}` to
   `{name: {path, curation}}`. One file to read, but it centralizes a per-
   collection fact and needs a migration for the plain-string form.

Either way: `curation` absent or unreadable ⇒ `human` ⇒ minting is refused. The
failure must name the collection and point at `folk review`, so an agent that
tries gets told where the proposal path is instead of a bare permission error.

**Guardrail worth stating in folk's own docs:** `curation: agent` licenses
*creating* entities, not editing ones a human wrote. If a human has edited a
person file in an agent-curated collection, that file is theirs — folk's
existing "only a human edits Bedrock" rule still holds for it.

## Work order for the next session

1. ~~Decide the gate question above. Nothing else should start first.~~
   **Done 2026-08-09** — option 1 landed (`prompts/` in `GATED_TEXT`).
2. ~~`folk render --format dream` — person and Locus, JSON out, tests in folk.
   Purely additive to folk; no dreams changes needed to land it.~~ **Landed
   2026-08-12** in the folk repo (`ecd4bae`): `folk render --format dream
   <person:slug|locus:slug> --json [-C <collection>] [--out <path>]`. See
   `folk/render.py` (`render_dream`/`render_dream_json`) and
   `skills/folk/SKILL.md`'s "Proposed Consumer" section. Verified end-to-end
   against a scratch person and Locus file (both `--json` and readable
   output, `--out`, and the not-found error path) — not yet exercised against
   the real `dreams` folk collection on the machine that compiles (that is
   C0's remaining verify criterion in
   `render-robustness-and-fidelity.md`).
3. `dreamkit/folkref.py` — resolve `person:`/`locus:` refs, cache per compile
   run, fail loudly and by name when a ref does not resolve. **Already landed**
   per `git log` (`7a1d6b4`) — written against the format this item now
   provides; worth a recompile smoke test now that both sides exist.
4. ~~`frames.py` — accept prefixed refs in `cast:`, add `locus:`, keep bare
   names working.~~ **Landed** in `7a1d6b4` (same commit as item 3) —
   `_load_cast`/`_load_folk_figure` handle `person:` refs, `_load_locus_desc`
   handles `locus:` refs and bare names, both verified in code
   2026-08-12.
5. Migrate `my-project`: `sleeper` → **stays local cast** (archetypal,
   single-project; see decisions), and lift the beach out of twelve prose bodies
   into `locus:the-long-beach`. Recompile, diff, and read the diff carefully —
   this **will** change every compiled prompt, so do it as its own commit with
   nothing else in it.
6. ~~Update the `dream-draft` skill: `cast:` and `locus:` reference folk
   entities, and a drafting model may read them but must not write them.
   Local-cast figures may be freely created; only folk entities are
   reference-only.~~ **Done 2026-08-12.**
7. Create `open/folk/`, register it as `dreams-open`, and move
   `locus:the-long-beach` into it — it is referenced by `my-project`, an
   `open` project, and belongs in `open`'s own folk collection per the
   amendment above, not wherever it happened to be created first. Re-register
   the collection that currently owns it under its own matching name too, so
   nothing is left on the old bare `dreams` name.
8. `dreamkit/folkref.py`'s `_collection_for` — replace the hardcoded `"dreams"`
   fallback with a lookup derived from which dreams collection the compiling
   project belongs to (`dreams-<collection-name>`). Until this lands, every
   compile implicitly targets one collection regardless of which one the
   project actually lives in — harmless while there was only one, a real bug
   once there is more than one.

## Open questions for a human

- ~~Should a dream project be allowed to *create* folk entities, or only
  reference existing ones?~~ **Resolved** — both, in two places: the local cast
  dir is the unvetted nursery (create freely), folk is reference-only
  (graduation is a human act).
- ~~Does a Locus want dream-specific overlay fields too, the way cast does?~~
  **Resolved** — no; Locus stays pure.
- `folk surface` could feed a drafting session the cross-context facts about a
  figure that are worth remembering. Interesting, unproven, explicitly out of
  scope until the basics above work.
