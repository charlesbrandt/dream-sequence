# Design: collections hold metadata, never shared code

**Status:** the centralization is done; the plugin contract is proposed and not
started; the shared collection descriptor was **decided 2026-08-09** (JSON, if
folk gains `visibility`/`policy` — see below). Written 2026-08-09.
**Companion:** [`folk-integration.md`](folk-integration.md).

## Where this stands today

Centralizing the code landed on 2026-08-09. Before it, every project carried its
own forked `compile.py` and `render_batch.py`, so a fix to the render loop
reached one project and nowhere else — and the versions that survive on the render host
at `the old repo's copy of a project ` had already diverged from the prompts they
supposedly produced.

Verified state now:

- `open/` contains **no code** — no `.py`, no `.sh`. Text, YAML, and ledgers only.
- All logic lives in `toolkit/`, which is its own repo and contains no project
  content, which is what makes it shareable.
- Per-project variation is expressed as **metadata**: `config.yaml`'s
  `models.overrides.<model>` carries `cfg`, `steps`, `length`, `fps`,
  `style_prefix`, `extra_negatives`.

One fossil cleaned up 2026-08-09: `open/.gitignore` had ignored `__pycache__/`
and `*.pyc`, which only made sense when collections held Python. Removing those
two lines makes the rule visible — a `.pyc` appearing in a collection should be
a surprise, not a silently-ignored file.

## The rule

> A collection is **creative text plus metadata**. Code common to more than one
> collection belongs in `toolkit/`. Code genuinely unique to one collection is a
> **plugin** — declared, opt-in, and loaded through a defined contract, never
> imported implicitly and never a fork of something shared.

The test for whether something is metadata or a plugin: *could it be a table?*
Sampler settings, step counts, aspect ratios, negative-prompt additions, model
choice — all tables, all metadata, all already supported. A plugin is only
warranted when a collection needs behaviour the toolkit cannot express as data,
which so far has never actually been true.

## Proposed plugin contract

Do not build this until something real needs it. Written down now so that the
next time a project wants "just a small script", there is an answer that is not
a fork.

**Shape.** A plugin supplies adapters, and nothing else. The adapter interface
already exists and is the only extension point the render path has:

```
<collection>/plugins/<name>.py
    ADAPTERS = [MyAdapter()]        # same contract as dreamkit/adapters/*
```

**Discovery.** `dreamkit.adapters` scans collection plugin directories after its
built-ins and registers what it finds. A plugin may not shadow a built-in
adapter name — collisions are an error, not an override, so a collection can
never silently change what `flux1dev` means.

**Opt-in, per collection.** Loading Python out of a synced git repo is a trust
decision, and collections sync automatically every ten minutes on the render host. It
must be explicit:

```yaml
policy:
  plugins: true        # default false; absent means false
```

`status.py` should show which plugins a collection loaded, the way it shows
sync state. An unlisted plugin file is inert and reported, not executed.

**Promotion.** A plugin that turns out to be useful twice stops being a plugin
and moves into `toolkit/dreamkit/adapters/`. That migration is the success case,
not a failure — the plugin directory is a staging area, not a home.

## Collections as a shared concept

folk and dreams both have collections, arrived at independently, and they mean
overlapping but not identical things:

| | folk | dreams |
|---|---|---|
| What it is | a directory tree of person files | a git repo of projects |
| Registration | `~/.config/folk/collections` (JSON, name → path) | a `COLLECTION.yaml` in the directory |
| Selection | `-C name`, `$FOLK_DIR`, `folk context` | `--collection`, `--all`, defaults to open only |
| Partition by | domain (personal, work, characters, authors) | visibility (open, private) |
| Carries policy | no | yes (`deliver_external`, `subagents`) |
| Carries defaults | no | yes (comfyui url, aspect ratio) |

Both are right for their own use. The overlap worth sharing is small and real:

1. **A descriptor file in the directory.** dreams' in-tree `COLLECTION.yaml` is
   the better half of the design — a collection describes itself, so it is
   correct wherever it is cloned, and a directory without one is simply not a
   collection. folk's registry has to be maintained separately from the data it
   points at. A shared descriptor lets folk **auto-detect** collections the way
   it already auto-detects `journal/` and `loci/` roots, with the JSON registry
   kept for explicit overrides.

2. **Visibility and policy, which folk currently lacks.** folk keeps real people
   and fictional people in separate collections but has nothing that says *this
   one must never leave the machine*. dreams already fails closed on
   `visibility: private` and carries `policy.deliver_external` for exactly the
   "may an agent send this outward" question. folk has the same exposure the
   moment an agent surfaces facts from a personal collection into a chat.

Proposed shared shape, a superset of what dreams writes today:

```yaml
name: dreams
kind: dreams              # dreams | people | ...  — which tool owns the contents
visibility: private       # open | private; anything unrecognised means private
policy:
  deliver_external: false
  subagents: true
  plugins: false
  gate: human             # human | self; see schemas/README.md#who-may-write-the-gate
```

**Do not unify storage, discovery, or CLI.** The collections are different
shapes of thing and merging them would be a large change with a small payoff.
Share the descriptor and the visibility semantics; leave everything else alone.

Constraints to respect on folk's side: collections are config and never code
(no collection name may ever appear in folk's source), and folk is stdlib-only —
so a shared descriptor must be parseable without adding a dependency.

**Decided 2026-08-09:** the shared descriptor is **JSON**. folk's config is
already JSON (`~/.config/folk/collections`) and folk is stdlib-only, so JSON
adds no dependency on either side. dreams' `COLLECTION.yaml` currently requires
PyYAML; when the descriptor is shared, dreams either gains a JSON reader for the
shared bits or the shared reader ships a minimal parser the way folk's
`models.py` already does for its own YAML.

## Naming convention: one repo per dreams collection, one folk collection per repo

**Decided 2026-08-12.** Each dreams collection is its own git repo, named
`dreams-<name>.git` on the git server (`dreams-open`, `dreams-toolkit`, and one
per additional collection at whatever visibility it needs). This was already
the practice before it was written down — it just hadn't been stated as a rule.

A dreams collection that needs folk-backed figures or loci gets its own folk
collection, **colocated as a `folk/` directory at the top of that same repo**,
sibling to the collection's projects. Nothing about folk requires this: folk
resolves a collection by path (`~/.config/folk/collections` is a flat
name → path map) and does not care whether that path is its own repo or a
subdirectory of a larger one — confirmed by inspection, not just design. It is
a plain, git-tracked directory with no nested `.git`, following folk's normal
on-disk shape (`loci/<slug>/<slug>.md`, etc.).

Register it under a name that matches the repo, `dreams-<name>`, rather than a
bare generic name like `dreams`. Two reasons: it can never collide with folk's
other, unrelated collections (`personal`, `characters`, …), and the name alone
says which dreams repo owns it — no separate lookup needed.

**Why one per collection, not one shared collection:** a folk collection
colocated inside collection A but referenced by a project living in collection
B silently inherits none of B's visibility or policy — it carries A's. This
is not hypothetical: a locus referenced by an `open`-visibility project (fully
shareable, meant to be cloned anywhere) was found physically stored inside a
more-restricted collection's repo, which by policy is never cloned outside a
fixed set of hosts. The reference compiled fine on hosts that had that
restricted repo and failed to resolve everywhere else — not because sync was
missing, but because the data lived somewhere policy-incompatible with where
it was used. One folk collection per dreams collection, sharing that
collection's own visibility by construction, closes this off structurally
instead of relying on remembering not to cross-reference.

`dreamkit/folkref.py`'s collection lookup does not do this yet — `_collection_for`
falls back to a hardcoded `"dreams"` today. It needs to derive `dreams-<name>`
from whichever top-level dreams collection the compiling project belongs to,
rather than a single constant. See `folk-integration.md`'s work order.

## Work order

1. Delete the `__pycache__`/`*.pyc` lines from `open/.gitignore`. Trivial, and
   it makes the rule enforceable by inspection. **Done 2026-08-09.**
2. ~~Decide with a human whether folk wants `visibility`/`policy` at all. If
   yes, agree the descriptor's file name and format (JSON vs YAML) before either
   side writes a parser.~~ **Decided 2026-08-09:** JSON descriptor; whether folk
   actually gains `visibility`/`policy` is a folk-side call, to be agreed when
   folk-side code for `folk-integration.md` starts.
3. Leave the plugin contract unbuilt until a collection actually needs one.
   Point at this document when the question comes up.
