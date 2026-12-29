---
name: dream-sequence
description: Build and track AI-generated visual/audio pieces in ~/dreams — text-first projects in git, organised into collections, with readiness gates that decide when a project may spend GPU hours. Also covers 3D blockout films and interactive realtime scenes (three.js, controllable parameters, scrolling or ambient worlds). Load before working on any dream project, building an interactive scene, launching a render, or picking up where a previous session left off.
---

# Dream Sequence

Narrative assets treated like code: every creative decision lives in git as
plain text; rendered artifacts are cache.

## Start here, every session

```bash
~/dreams/toolkit/status.py
```

That is the whole orientation step. It reports, per collection: sync health, and
per project the phase, gate state, frame count, render progress, and any running
job. It only reads.

```bash
./status.py --ready final          # projects cleared for a full render
./status.py --collection private   # opt in to a private collection
./status.py --all                  # every collection cloned here
./status.py --json                 # machine-readable
```

Deep reference lives in the repo, not here:
`~/dreams/toolkit/README.md` (tools),
`~/dreams/toolkit/schemas/README.md` (the state files and gate semantics),
and `~/dreams/toolkit/docs/design/` (design notes: planned and built work).

| Reference | Read before |
|---|---|
| `references/blockout.md` | building or changing a 3D scene or animated blockout film |
| `references/blender-rigging.md` | building a rig, animating a walk, using a motion library, or running Blender headless for a blockout film |
| `references/releasing.md` | publishing a toolkit, collection or project that began in private |
| `references/interactive.md` | building a realtime scene with controllable parameters (three.js, keys, sliders) |
| `references/character-study.md` | designing a character, exploring looks or styles for one, or making a character sheet |
| `references/motions.md` | a story needs a character to move, or a new movement was built |
| `references/motion-capture.md` | turning a video of a person into 3D motion, or refining a captured movement |

## Writing versus operating

This skill is the **operator's** guide — models, gates, preflight, renders,
recovery. Pure writing work has its own skill:

> **`dream-draft`** — the concept, the look, the frames, the cast. Plain
> markdown and YAML, no engine knowledge at all, safe for a small local model.

Hand drafting to `dream-draft` and keep everything that spends GPU time here. If
a session is only editing prose, frontmatter, or `config.yaml`, it does not need
this skill at all.

## Workspace layout

`~/dreams/` is a plain directory. The toolkit is a repo; each collection is a
repo. Canonical remotes live on a shared git server; whichever host does the
rendering syncs itself back automatically.

```
~/dreams/
├── toolkit/      # shared tooling — no project content, safe to share
├── open/         # collection (visibility: open) — toolkit reference examples
├── personal/     # collection (visibility: open) — the default home for new work
└── private/      # collection (visibility: private) — kept out of common memory; restricted hosts only
```

Collections and projects must each sit **exactly one level down**; nesting is
invisible to every tool. Group projects by a field (`origin:` in `config.yaml`),
not a sub-folder. The steps for adding a collection, or moving a project between
collections (the gate goes `BROKEN`, and `renders/` must be copied by hand), are
in the toolkit README.

**The privacy boundary is what is cloned on a machine**, not what the tooling
filters. A `private` collection is never cloned on a laptop. `status.py` fails
closed on top of that, showing only `open` by default. ComfyUI itself sits
outside the boundary: a running job's prompt is visible to anyone on the LAN at
its API port.

**New projects are created in `personal` by default**, with `origin:` set in
`config.yaml`. `private` is only for work the creator has said they want kept
out of the common memory: never choose it on their behalf, and never move work
out of it without being asked. `open` holds toolkit reference examples, not
personal work, and only receives what a human places there. Do not create a new
collection for one project; `personal` is the catch-all.
Commit under the user's global git identity, with no co-author trailers (their
correction, 2026-12-13); an agent's delegated gate still names the agent in
`approved_by`.

A project lives at `<collection>/<project>/`:

```
my-project/
├── state.yaml             # phase, status, gate — human-authored only
├── README.md              # the concept
├── config.yaml             # globals every frame inherits
├── frames/NN-slug.md      # frontmatter (params) + prose (the scene)
├── cast/                  # optional character/entity descriptions
├── prompts/               # compiled, committed — the literal bytes sent
├── renders/manifest.jsonl # append-only render ledger (renders/ is gitignored)
└── docs/                  # journal, notes
```

## Phases and the gate

Phases follow the real cost curve, which is steep — a still is a couple of
minutes, a test clip tens of minutes, a full render hours:

`draft` → `storyboard` → `test` → `final` → `shipped`

A project may spend GPU hours only when a **gate** says so. The gate lives in
`state.yaml`, is written **only by a human**, and names an approved commit:

```yaml
gate:
  cleared_for: final
  approved_commit: a1b2c3d
  approved_by: alex
  approved_at: 2026-08-08
```

Because it is bound to a commit, it invalidates itself. Edit `frames/`,
`cast/`, `config.yaml`, or `README.md` and it reports `STALE`. If the approved
commit never reached the remote it reports `UNPUSHED` — an approval no other
machine can see is not an approval. Committing a manifest mid-session does *not*
knock the gate over.

**Never write a gate on the user's behalf** unless the project's **effective
delegation** is `gate self`. Delegation is per project and capped by folk
(`docs/design/per-project-delegation.md`). The project asks in `state.yaml`,
which is human-owned, so never add or widen this block yourself:

```yaml
delegation:
  gate: self          # an agent may write the gate (default: human)
  cast_define: self   # an agent may create/define local cast/*.md (default: human)
```

folk caps it: the request holds only if every `person:`/`locus:` the project
references resolves `depict: agent` in folk (`folk render --format dream
--json` → `delegation`). One real person at `depict: human` means a human
approves, however fictional the rest of the cast. An entity at `depict: none`
must not be rendered at all, even with a human's approval, and preflight
refuses it. `./status.py` shows `— not gated (self OK)` when an agent may gate
and `(self capped by folk)` when it asked but may not. When you do write a gate
under delegation, add `delegated: true` and put your own name in
`approved_by`. preflight refuses a `delegated: true` gate whenever the
effective delegation is not `gate self`. Collection-wide `policy.gate: self`
in `COLLECTION.yaml` is a deprecated alias for the project key, still capped
by folk.

For folk-backed cast, defining the figure follows folk, not the project: an
agent rewrites a folk entity's description or `## Appearance` only through
`folk define <ref> <section>`, which refuses unless folk resolves `define:
agent` for it and no human has edited the file since. Elsewhere, propose the
change for `folk review`.

Either way, an ungated project showing `— not gated` is the correct state, not a
gap to fill. See `schemas/README.md`'s "Who may write the gate" for the full
reasoning. Delegation does not relax any of the cost/safety checks in
`preflight.py` (memory, ComfyUI version, idle queue, model files). Those still
run and still matter whoever wrote the gate.

## Before any long job

```bash
~/dreams/toolkit/preflight.py <project> --phase final --model minimax_h3
```

Exits non-zero and refuses. It checks the gate, delegation (no `depict: none`
entity, no agent gate beyond what folk allows), that the tree is clean and
pushed, ComfyUI's version, an idle queue, free memory against the model's
budget, and that model files are at full size — a partial download still appears
in `/object_info`.

The memory check is not theoretical: an underestimated `requires_gb` can OOM-kill
the render host outright — the largest models can be a large fraction of total
system memory. Budgets live in `~/dreams/toolkit/model_profiles.yaml`; raise a
`requires_gb` after an OOM rather than rediscovering it.

**Other sessions share the render host and the project tree.** Before queueing, look at
ComfyUI's `/queue`; an untracked or modified file you did not write may belong to
a running session, so leave it uncommitted (commit only your own paths with
`git commit -- path`). It still makes preflight refuse.
Before editing code in a project, check for other sessions (`ListAgents`) and ask
one that is working there which files it holds: a render in progress imports the
code you would change. When handing the files over, commit and push your work
first and tell them what their rewrite has to keep. For long
unattended batches, use a job queue or runner on the render host itself, so the
batch does not depend on a desktop session staying up.

## Adapting a published text

Save the text in the project (`source/`) unmodified, with where it came from and
a checksum, and check the rights of the edition and of any illustrations
separately. Write frames from that file, not from memory: record which traits the
text states and which are design choices, since a well-known story carries many
that are only from later adaptations.

**Drafting several adaptations at once.** One agent per work, each writing only
its own project and source folder (and new cast entries), with no git, render or
queue. One coordinator then checks, commits, gates and queues them one at a time.
Tell every agent which delegations the project has: without `cast_define: self`
it must not write local `cast/*.md`. When committing a shared cast collection,
name each person's folder; a parent folder takes in the other agents' half-written
files.

### Taking a text to a ready-to-queue storyboard (runbook)

For a picture book adapted from a public-domain text, stop at "ready to queue": nothing is submitted until someone
with the render host queues it. What one project teaches goes in that project's `docs/notes.md`; add here only a
general trap, as one line of the checklist.

Steps:

1. **Text first.** Save the edition unmodified with its sha256 and a rights note (follow the collection's own intake rules). Read the
   date the text itself gives; a later printing than the one a list names is common.
2. **Look.** Pick a medium no other project in the collection uses (compare each `config.yaml` `aesthetic:` block), and not a
   living tradition's visual idiom. Describe a method ("drypoint and aquatint, one ink on cream paper"), never an artist.
3. **Figures.** Plan each figure's states before minting: one `## Appearance: <name>` section per checkpoint. Recurring
   figures are folk people (see the folk checklist). Cast overlays carry rendering hints only; local `cast/*.md` need
   `cast_define: self`, otherwise put the figure in folk or in the frame prose.
4. **Frames and seeds.** One frame per step of the text, in order. Pin a seed per frame (config seed plus the frame
   number). Put every avoidance in positive words; the engine may have no negative input.
5. **Absent-word scan** on frames, config, folk files and then the compiled text (see the checklist). Fix before compiling.
6. **Compile, then read every `!` line.** `compile.py <collection>/<project> --model <engine>` (the collection path, not a
   bare name). `compile.py --check` also reports other engines as "out of date", which is expected. Check the compiled
   text fields (`clip_l`, `t5xxl`), not the whole JSON: the word "text" is a node key there.
7. **Commit and push** the text, folk files and prompts before any gate. `preflight.py` refuses an unpushed or dirty tree.
8. **Gate, if delegated.** Only under `delegation: gate: self`, with `approved_commit` set to the pushed text commit and
   `delegated: true`. Commit it separately. If a harness blocks that commit, leave the gate out and record the exact
   YAML in the project's `docs/notes.md`; do not route around the block.
   Queueing is a separate approval. An owner may give it as a standing instruction for a class of projects (for example,
   exploratory stills on spare overnight capacity); read the collection's notes, and queue at low priority when so.
9. **Dry run.** `render.py <project> --dry-run --phase storyboard` lists every frame (it refuses without `--phase`).
   `preflight.py <project> --phase storyboard --model <engine>` should fail only on the gate and the working-tree line.
   Read its memory line as a number to check on the render host, not as a pass.
10. **Outline and who's-who** for the review page (see "Story outline and who's-who"). Not gated and not needed for
    rendering, so it can run while stills are queued.
11. **Record it.** The project's `docs/notes.md` (status, sources, choices, the gate YAML, the queue command and its
    preconditions), the `ROADMAP.md` line marked "prepared, gate pending", and the render host's list of ready
    projects, if you keep one.

**Checklist of traps** (de-duplicated from the per-work entries)

Text and rights
- Gutenberg: read the `Title:`, `Author:` and `Translator:` lines with `curl -r 0-3000`, not the record page. A header
  with no `Translator:` line is common in a collection; search Gutenberg by the tale's title for a single-tale release
  that names one. If the named translator is not on Gutenberg, search archive.org by
  `creator:` or `title:`; a microform or one-book item is not a full text. Otherwise use another pre-1931 translation
  and record the swap in `sources.md`.
- An illustrated release can be the wrong text: check the `Illustrator:` line and whether a translator is named before
  using a modern Gutenberg text as the source.
- A header that names no printing: "edition not identified" in `sources.md`, with the reason. Do
  not name an edition from memory.
- A compilation that quotes several tellings: name the telling followed, and list the variants left out with their
  line numbers. Their own words are not carried into the adaptation.
- A selection made from another language's version: read the preface for the base text; record it.
- A text may name no translator at all (a collection): record "translator not named" in `sources.md`, not a guessed name.
- Two scans of one year can differ in completeness and publisher: check the publisher, and the contents page before
  cutting a tale's range. Save the whole scan, and the tale's range in `sources.md`.
- A set of volumes is several archive.org items: find the volume by searching the saved text for the first line of the
  poem. A second-language text on facing pages: save all, use only the English in facts.
- archive.org text downloads redirect: use `curl -sL`, and check the size (a plain curl gave an empty file).
- Long texts: a word-set comparison with the Gutenberg text settles a printing (a spelling change such as "chuse" shows
  the difference); OCR noise shows as words not in the scan.
- US rights: the notice year Y gives public domain from 1 January Y+96; a later renewal notice does not move it.

Look
- Not a tradition's visual idiom: no woven or printed pattern, no symbols, no regalia. A tradition's craft as the medium
  (a court craft, or a cloth): plain, one colour, no motifs in any frame; name the craft's
  closeness to the setting in `docs/notes.md`.
- A trickster animal is drawn as the animal it is, not as a grinning human. Keep the setting to plain everyday things.
- A colour or style sentence that names a character puts that character into scenery shots (a turtle in an empty
  sky). Keep the look text free of cast names.
- An object a figure must hold exactly (a stick in a mouth) may not be reachable with image prompts in any style tried;
  plan a 3D blockout for it.
- A deity or sacred being: draw its visible effect (light, sea, wind), with no face and no body; say so in
  `characters.md` and `docs/notes.md`.
- The plates of the edition in hand stay out of the look entirely.

Folk figures
- `folk lookup "<name>" --json` first.
- Mint in one script with `sys.path.insert(0, "<folk checkout>")` at its top (`PYTHONPATH` is ignored under `python3 -I`),
  then `person.create_person_file_as_agent(collection_dir, slug, name, body)`. The body starts at `## Voice`, with no
  `# Name` heading (folk writes the heading, and a second one doubles it). `## Tags` closes the body.
- Everything in `## Voice` and `## Appearance` reaches the prompt verbatim. Keep Voice to plain traits; leave out
  production words ("in later frames") and any word meant absent. The Appearance is the only look the image model gets.
- Name the clothing of every adult in `## Appearance`; an image model otherwise leaves the body unspecified.
- Each name in a frame's `cast_checkpoints` needs its own `## Appearance: <name>` section, written at mint. A missing
  one fails `compile.py` ("no checkpoint 'x' -- available: ..."). Check the names match the headings exactly.
- A checkpoint's words must fit where the frame puts the figure: "standing on firm ground" is wrong in a frame where
  the figure sits in a boat. Read each checkpoint against the frame's place before compiling.
- Mint one slug per call. A loop fails on its second slug after you delete only the first folder (`FileExistsError`).
- Never hand-edit a minted file: the stamp records a hash of its text, so a hand edit breaks it. To change one, remove
  its folder there, commit, mint again with the same slug, and commit that with a pathspec.
- Folk minting commits to the repo that holds the person files. If that push is refused, the render host has no persons (`person:x not
  found`): record the local commit hash in the project's `docs/`, and list the push as a precondition.

Frames
- A frame value containing a colon (`camera: two halves: above, below`) breaks the YAML front matter. Rephrase it or quote
  it. A project title with a colon is quoted in `state.yaml` too, or preflight reads the delegation as `gate human`.
- A frame body is picture description only. A remark about the picture ("the picture does not say so") is itself an
  absent word; write what the viewer sees.
- A walk through places: write one camera sentence and repeat it word for word in every frame of the walk; reuse the
  first room's sentence for a return. Record the order in `docs/notes.md`.
- A landscape frame may omit `cast:`; it still compiles.

Absent-word scan
The image model reads an absent word as content ("no crown" drew a crown; "no time of day" reached the prompt). Scan
frames, `config.yaml` (`aesthetic:`, `audio:`, `dynamics`), folk Voice and Appearance, and the compiled `clip_l`/`t5xxl`
text for: no, not, nothing, without, never, none, nor, neither, nobody, empty, bare (bare feet, bare earth), gone,
missing, absent, only, alone, still (in a time or action line: "hot and still"), under, unless, "does not", "do not",
"not yet", and the `un-` words (unswept, uncrowned). Rewrite positively ("timeless", "calm", "keep beating", "tied at
the arms", "vanished"). False positives to clear by hand: "under" in a plain location, "alone" when it states a shape
("standing alone"), and "unease" (rewrite if it is easy: "worry").

Scenes that are adult, violent or sacred in the source
- An adult source scene (a bedroom, a sleeping lover): stage it as the lamp and the sleeper's head or wings; name the
  clothing in folk Appearance; say what was reduced in `docs/notes.md`.
- A beheading or a violent end: the blow falls below the picture's edge, or the moment before is drawn and the cutting
  is left out; a neck wound is one thin red thread at most. Say the choice in `docs/notes.md`.
- Blood is a dye on cloth, or left out. The dead are still figures, or a closed book.
- A nested tale: stage the outer frame and one nest; list the nests left out in `docs/notes.md`.
- A struck figure's blow falls outside the picture.
- A figure that changes across the frames (blind, stripped, cracked): one checkpoint per state, each its own section.

Gate and queue
- The gate is the owner's decision, or an agent's only under `delegation: gate: self`. Never write it on someone else's behalf.
- `preflight.py`'s working-tree line counts every uncommitted file in the whole collection; another project's leftover fails
  every project's preflight. Commit only your own paths with a pathspec (`git commit -- <paths>`). For a hunk inside a file
  that holds someone else's uncommitted hunk, stage the HEAD version with your edit applied (`git update-index --cacheinfo`),
  and leave the working copy as it is.
- `status.py` takes no project name as a positional argument.

## Rendering on a host other than the one you wrote on

A project with folk refs needs, on the render host: the pushed project and folk
collection, a folk new enough to report `delegation`, and that collection
registered in `~/.config/folk/collections` with an absolute path (`~` is not
expanded). `FOLK_BIN` selects the folk executable. Symptoms: `person:x not found`
is the registration or an unpushed person file; a delegated gate refused with
every entity at `depict: human` on one host only is an old folk there. The tools
take a project name, not a path.

## Revising after the first renders

**Start from `renders/index.html`.** `render.py` rewrites it after every run
(`--index` rebuilds it alone): frame text beside every take, newest first, so a
round can be compared with the one before at the same seed. Record each round's
faults in the project's `docs/`, dated, with the model, before changing the text.

**Pages for the owner to review.** `renders/index.html` shows the project's
`summary.md` (the README's opening without one) above its frames, and every
rebuild also refreshes `<workspace>/index.html`: each project of an `open`
collection that has a render on this host, newest first. Give the owner that one
page rather than a list of files.

An adaptation's page also shows, when the files exist, `lessons.md`, `about.md`
and, under each frame, the source lines named in `passages.yaml`:

```yaml
source: source/book.txt          # inside the project
tale: [100, 900]                 # 1-based, inclusive
frames:
  010-a-door: [100, 130]         # or several: [[100, 130], [400, 410]]
```

### Story outline and who's-who

`outline.md` turns the page into layers: parts, then scenes, then a plain retelling, then the source text. It replaces
"Read the whole story" and the passages under each frame. Cut where the story turns, not by chapter. Format:

```markdown
source: source/book.txt

## 1. A part

One-sentence gist.

### A scene

One-sentence gist.

lines: 100-140
frames: 010-a-door

The retelling, in plain modern English, saying only what those lines say.
```

The `## Who's who` section of `about.md` is its glossary, one bullet per character
(`- **The reed**, who says... <!-- also: reeds -->`). Names in the outline show their entry on hover or tap. Matching
is case-sensitive, a leading "The" is optional, and `also:` adds other wordings.

**Write the first summary with the strongest model available.** Its errors carry into everything built on it. In a
22-scene comparison (2026-12-28) the two larger Claude models made almost no major errors; a 35B local model and a
small hosted one made several, including reporting or garbling a character's lie.

**A long book: top-level overview first.** `scripts/outline/overview.py --plan plan.json --out <workdir>` drafts from
headless Claude Code (Opus by default), checks each chunk against its text in a second pass, applies the findings
whose quotation is found, and writes `outline.md`, a who's-who and `review.md`. The plan names the chunks (file, line
range, what to ask); keep it in the work's folder. It uses the Claude subscription, so a long book is a real share of
a usage window.

- A check by the model that wrote the draft finds little (nothing in 12 of 15 books of one poem). A clean `review.md`
  is not proof; spot-check entries against the source.
- Characters who share a name need telling apart in the who's-who (`overview.py` merges them in a separate pass).
  Read the entries for the names you know are doubled.
- A work in several volumes: join them, unmodified and in order, into one more file under `source/`, so the outline has
  one set of line numbers. Say so in `sources.md`.
- Before counting a draft's odd phrase as the model's error, read the source line: editions carry misprints and
  ambiguous sentences.
- A folder with no frames still gets a page: `dreamkit.indexpage.build(Path(<folder>))`.

**For trials, a local model** can draft a single tale without a long assistant session:

```bash
scripts/outline/outline.py --source <project>/source/book.txt --source-as source/book.txt \
    --lines <first>-<last> --passages <project>/passages.yaml --story "Title" --out <workdir>
```

It needs an OpenAI-compatible server (`--url`, or `$GUFO_URL`), sends it the whole tale once and then each scene, and
writes `outline.draft.md`, `whos-who.draft.md` and `review.md` to `<workdir>`, never into the project. A rerun resumes
from its cache. Then, before copying anything in:

1. Read every item in `review.md` against the source.
2. Read each scene's retelling against its lines. The model's check of its own work misses things.
3. Check the glossary: one entry per character, no character missing, no `also:` word that can mean two people.
4. Add claims to `facts.jsonl` only for what was read in the source.
5. Rebuild with `render.py <project> --index` and open the page.

Expect real errors. In two trials on a 1,100-line tale in Elizabethan English (a 35B local model), the drafts had
usable scene cuts and glossary groups, but each still got who-did-what wrong, told a character's lie as fact and lost
a turn of the plot between two scenes. The model's own check missed most of these and raised some false ones. Errors
in a retelling carry into the glossary, so fix the outline first. Retellings also run longer than a hand-written gist.

The whole tale has to fit the model's context. A very long book needs one run per section, merged by hand.

These files and `summary.md` are not gated, so editing them leaves an approval
standing. To find the ranges, list the line number and opening words of each
paragraph within the tale, then print the first and last words of every chosen
range and read them against the frame. Redo this after adding or renumbering
frames, or replacing the source file. Scans carry page headers, footnotes and
recognition errors, and a long range can run past the tale into the editor's
notes: check where the last one ends.

Looking at real pictures always sends the text back for edits. The loop, as
it worked on a picture book:

1. Make a contact sheet per model so all frames can be judged together
   (PIL, one 2-column image per model), and read the individual frames the
   sheet flags. Judge each model separately; their faults differ.
2. Edit `frames/`, `cast/`, `config.yaml` (see dream-draft's list of things
   image models get wrong). Recompile **every** model you will render, then
   commit and push the text and prompts.
3. The gate is now `STALE`. Where the project delegates (`delegation: gate:
   self`), re-gate yourself at the new commit and push; otherwise ask the
   human.
4. Re-render. Frames whose compiled bytes changed are queued again; the old
   numbered files stay on disk beside the new ones, so a pinned seed gives a
   before/after pair. Readers should take the newest complete row per
   (frame, model).

**Preflight refuses on any uncommitted text file, including
`renders/manifest.jsonl` itself.** A run that renders one model, then starts
another, fails the second preflight because the first run's new ledger rows
are uncommitted. When chaining models in one detached shell, commit and push
`renders/manifest.jsonl` between runs (the sync timer will do it eventually,
but not before the next preflight). The same applies to anything else you add
to the project, such as a `book/` folder: commit it before rendering.

**A children's-book page from the ledger.** `scripts/picture-book/build.py`
(captions in the project's `book/captions.md`) writes a self-contained HTML page under the
gitignored `renders/`, with a model switch, and shows a "not rendered yet" or
"not on this host" placeholder instead of a broken image. It is a good
template for any still-image project. To screenshot it headlessly, the snap
`chromium` can only write inside `$HOME`; write there, then move the file.

## Ideas, goals and dormant projects

`ROADMAP.md` at the root of the default collection (hand-edited) holds what is not yet a project: ideas,
experiments to run, and the next steps for each active project. Read it at the
start of a session next to `status.py`; add a line when an idea comes up, and
keep phase, gate and render facts out of it (`status.py` owns those). A project
nobody is working on is `status: paused` in `state.yaml`, never deleted. The
idea of rendering only what is being watched, and of mixing styles or pinning
to a reference image, is written up as unbuilt design in
`docs/design/watched-builds-and-style-references.md`; do not build it
unprompted.

## Choosing a model

Do not rely on a model list written here; it goes stale within days. The
current picks, timings, wiring and bake-off results belong in your own
ComfyUI notes (a skill or a doc next to your server), with the comparison process
beside them. Read those first, then check which models this toolkit has an adapter for
(`dreamkit/adapters/`, `model_profiles.yaml`); the toolkit can lag the skill,
and a model with no adapter cannot be rendered through `render.py` yet.

Two project-level habits hold whichever models are current:

- Judge models on the project's own frames, same pinned seeds, before choosing.
  Bake-off prompts are not your cast and scale.
- Cast fidelity (named people, relative size, how many animals) is the thing to
  compare for a story with recurring characters, not just how pretty a single
  frame is. On one picture book (2026-12-11, Flux Krea vs HiDream I1) one model
  kept cast, scale and counts and the other made the moodier single-subject
  frame; record such findings in the project's `docs/`, dated, with the model
  names.

## Sync

A `dreams-sync.timer` systemd **user** unit runs on the render host every 10
minutes (linger enabled, so it survives logout). It commits and pushes only
machine-written metadata — `renders/manifest.jsonl`, `jobs.jsonl`, generated
manifests — and deliberately leaves creative text uncommitted, reporting it as
drift.

That human/machine split is the rule that makes auto-commit safe, and it is
enforced in one place: `dreamkit/gitstate.py:is_machine_written`.

```bash
~/dreams/toolkit/sync.py --dry-run    # never touches the index
```

To check the timer itself, use the usual systemd user-unit commands
(`systemctl --user status dreams-sync.timer`,
`journalctl --user -u dreams-sync.service -n 20`) on whichever host runs it.

`*.jsonl` carries `merge=union` via each collection's `.gitattributes`.
Append-only alone does **not** make a file conflict-free — two machines
appending at EOF conflict without it. Readers therefore tolerate duplicate and
out-of-order lines.

## The creative pipeline

Five stages, each commit-shaped. Move forward when the previous stage is stable;
loop back freely. Never skip to rendering before the text is locked.

1. **init** — `README.md`: a logline and a few paragraphs. Names the theme and
   the feeling, not the mechanics. Commit when you can say it out loud without
   hedging.
2. **config** — `config.yaml`: aspect ratio, aesthetic anchors, palette, audio
   bed, target models, seed strategy. Set before drafting so frames stay
   consistent.
3. **draft** — `frames/NN-slug.md`: YAML frontmatter for machine-readable
   params, prose body for the scene. The prose is the description prompt; the
   frontmatter is the modifiers. Frames declare only what *differs* from config.
   You live here longest.
4. **compile** — frames + config → `prompts/`, one file per frame per engine.
   Mechanical; no new creative decisions. Commit the compiled prompts — future
   you wants the literal string, not to re-derive it.

   ```bash
   ~/dreams/toolkit/compile.py <project> --model flux1dev
   ~/dreams/toolkit/compile.py <project> --check   # do the prompts still match the text?
   ```

   **Read the `!` lines.** They mark input the frame declared that did not reach
   the prompt — a negative the engine has no input for, `cast_overrides` on a
   folk ref, a `cast:` name with no file. None of them stop the render, and all
   of them mean you are about to get a good render of something you did not ask
   for. They group by message, so one line covering twelve frames is normal.

5. **render** — spend GPU time. Append to `renders/manifest.jsonl`. Binaries
   stay out of git; the manifest is the bridge back to them.

   **The ledger is workspace-wide; the bytes are not.** `manifest.jsonl` is
   committed and travels to every host, so every clone claims the render
   exists — but `renders/` is gitignored, so the files only ever live on the
   machine that ran `render.py`. A row is a claim that a render happened, not a
   promise that this machine has it. Anything reading the manifest has to check
   for the file and name the host that is missing it. (Measured 2026-09-20:
   one project's 101 rows had 0 files on one host, 1 on another,
   and 100 on a third — in a pre-migration tree at that.) When moving a project
   between layouts, move `renders/` too; `git` will not, and nothing will warn
   you, because the manifest looks complete everywhere.

   ```bash
   ~/dreams/toolkit/render.py <project> --phase test --model flux1dev
   ~/dreams/toolkit/render.py <project> --dry-run     # what would queue, no GPU spent
   ~/dreams/toolkit/render.py <project> --reconcile   # after a crash
   ~/dreams/toolkit/render.py <project> ... --force   # re-render finished frames
   ```

   **Run `--dry-run` first whenever you are not certain what a command will
   queue** — after editing frontmatter like `cast_checkpoints`, after a
   `--frame` filter change, or any time the job list matters more than usual.
   It runs preflight and prints exactly what would be submitted (model,
   resolution, seed, estimated time per frame) without spending GPU time,
   catching a stale/unpushed gate or a wrong `--frame` match before either
   costs anything.

   `render.py` submits the committed prompt **byte for byte** and runs preflight
   first, refusing on any failure. It appends `queued` to `jobs.jsonl` the moment
   the job is accepted, so stopping the watcher never loses the job — it stays
   `running` in the ledger until `--reconcile` settles it against `/history`.

   **Re-running is safe and cheap.** A run skips frames already complete in the
   manifest (matched on the compiled bytes, and only when the file is actually
   on disk) and reconciles abandoned jobs before queueing anything. So the right
   response to a render that died halfway is to *run the same command again* —
   not to start over, and not to hand-pick the remaining frames.

   **A pinned seed makes re-rendering a controlled comparison, not just a
   retry.** Same seed, one thing changed (prose, `cast_checkpoints`, a fix) —
   the new numbered file in `renders/<slug>/` and the previous one are
   directly comparable, isolating exactly what the change did. Useful for
   validating a fix actually worked, not just that it compiled: read *all* the
   sibling images for a slug, not only the newest, when judging whether a
   change landed.

   > **If you are an agent with a command timeout, read this.** A flux frame
   > takes 80–130s and some agent terminals cap a command at 180s, so a
   > foreground render of more than one frame **will** be killed mid-job. Before
   > this was understood, the retries re-rendered every finished frame — with
   > pinned seeds, producing byte-identical duplicates — and left the in-flight
   > job orphaned on the server. Both are now handled, but the timeout is not:
   > launch long renders detached and collect them with `--reconcile`, and
   > never assume a killed command means the render stopped. It did not.

Use git the way the pipeline invites: branch per variant
(`git checkout -b palette/warm`), prefix commits with the stage, roll back
upstream rather than patching frame-by-frame, and tag shipped cuts.

## Video tests

State as of 2026-12-14, from tests on one picture book. Video models move fast;
check for newer findings before relying on any of this.

- **Most local video models now finish a clip** (WAN 2.2 14B, LTX 2.3 and 2.5,
  Kandinsky 5 and 6, H3 turbo), as hand-built ComfyUI graphs, not through the
  toolkit's adapters. Keep timings and graphs in your ComfyUI notes.
- **The toolkit's H3 budget is unchanged** (`requires_gb` 108 against a 107.4 GB
  limit, so it is still refused). Do not lower a budget or submit around a refusal
  without the human's say-so.
- **For a shot with a 3D blockout**, the best route was: styled keyframe from the
  same camera, then WAN 2.2 Fun Control driven by the depth film. See
  `references/blockout.md`.
- **A polling memory guard does not protect the host.** `guard.wait_for_job`
  interrupted at 6 GiB free and the kernel still OOM-killed ComfyUI.
- **The `wan22_i2v_14b` adapter is incomplete**: it loads only the high-noise
  model. Do not judge WAN 14B by it (with both models it works well).
- **Motion text alone is weak for a precise gesture.** A kneading cat looked
  like he was collapsing. Style, room and cast did hold.
- **A keyframe pins the whole picture**, not one character: everyone else is
  pulled back to their keyframe pose at that moment.
- **Keyframes from an edit model:** name the size of the movement ("only a
  finger's width above the pillow"), since "clearly lift" gave a wave, and
  paste back only the edited region
  (`scripts/keyframes/paste_region.py`).
- A frame's pinned `seed:` ignores `--seed-offset`, so a second seed means
  editing the frame.
- **3D blockout** gives exact gestures and camera moves without a video model:
  see `references/blockout.md`, which also covers rigging and animating in Blender.

## Movements

Search before inventing one: `~/dreams/toolkit/motions.py <words>` for movements we
have, then `~/dreams/toolkit/motion_library.py <words>` for the local mocap
catalogue (about 3,700 permissively licensed clips); both take plain words like
`tired walk`. For a new capture, `toolkit/motion_classify.py <clip.bvh>` proposes
its action and direction. After
building or trying a movement, or finding a library, add or update its card
(`references/motions.md`).

## Model notes

Engine specifics — workflow shapes, encoder/VAE pairings, node chains, measured
runtimes — belong in your own ComfyUI notes, not here. For MiniMax H3
specifically, hand over to that skill's operator guide, which is written to be
followed literally.

H3 is first/last-frame → video **with native audio in the same pass**. A "frame"
is really a shot: two keyframes, a length on the `17k+5` grid, and audio that
must be wired into `CreateVideo` or the render is silent and wasted.

## Retiring an old project tree

Before archiving or deleting a superseded tree, check for untracked or ignored
project folders. One ignored folder once held a project's only real copy, and
its own remote held a stray commit rather than the piece.

## Not yet built

- **In-toolkit viewer.** The toolkit ships no viewer. One that reads
  `status.py --json` and the ledgers should render a contact sheet (frames x
  models, siblings per cell at a pinned seed) and report per-row locality rather
  than assuming the bytes are local.

- **`weights:` in frame frontmatter is inert.** Frames may declare
  `weights: {<entity>: <float>}`, but nothing consumes them — zero references
  across `dreamkit/*.py` and `compile.py` — and they are not covered by the `!`
  warning mechanism either, so a frame can declare weights that silently never
  reach the prompt. That is exactly the failure `!` lines exist to prevent.
  Either wire them into the adapters or drop them from the frame schema.

- **Scoping a reader.** `status.py --collection X` is *additive* — it includes a
  non-open collection by name and can only widen what is returned, never narrow
  it. A consumer that must serve only some of the collections present on a host
  has to enforce that itself, on every route that can enumerate. If narrowing
  becomes a common need, `--only` belongs here rather than in each reader.

Two shapes are wired from documentation rather than from a completed render —
`flux2dev` and `zimage` carry `verified = False` in their adapters, and
`compile.py` says so when it compiles them. Test one cheap frame before letting
anything expensive depend on either.

## Sound for a code-animated film

Work sound times out of the animation code, not by ear,
and keep a shot `ORDER` list so a reordered film and its sound stay in step. A listening page under
`renders/` that plays each candidate against the picture makes the choices quick to review.
For music in a realtime scene (a track per zone, crossfades, what a browser allows from
`file://`), see `references/interactive.md` instead; that is not the film pipeline.

**Effects and narration for a Blender-animated sequence (yoga-sutras, 2026-12-20).** Pattern that worked:
one sound per frame, written from the frame's `motion:` line in `sound/prompts.py` (natural sound only,
no music or voice, room tone plus one or two events); `jobs.py` writes a ComfyUI job per take (LTX 2.5
audio-only graph, copied from `james/sound/graphs.py`) and `runner.py` runs them on the render host,
through its job queue if it has one (228 takes, 4 per sound, finished in well under an hour, ~7 s
each). Takes come out very quiet (peak 0.03-0.05): normalise in the mix, do not read quiet as
failed. Narration is Maya1 (`translation/voice/`), one wav and json (`audio_s`) per sutra. Take choice
goes in `sound/picks.json` (default 00, unlistened until the owner picks). The mix lines each effect's
first strong onset up with its cue time and builds the sequence length from the narration; see
`references/blockout.md` for the film pipeline and the blender skill for animating through the ink look.
Do not place a cue at 0 s: the lead-in should show the picture before anything sounds. A frame that asks
for silence (yoga-sutras 69, the bell) is silence in the mix, not a generated file.

**Joining many scene films into one** (yoga-sutras `sound/join.py`, 2026-12-22: 84 clips, 42 minutes, about
2.5 minutes to run). Take the order from the storyboard, not the file names (inserted scenes are numbered at
the end), and stop if a scene has no film. Re-encode each clip to one size, rate and pixel format with **PCM**
audio padded or cut to the picture's length, concat-demux those, and encode audio to AAC once; this keeps
sound from drifting across the joins. Fit odd shapes (a wide diptych) with scale-and-pad. Before calling it
done, compare the narrated lines across scenes: two scenes may speak the same line, which is invisible
clip by clip and obvious in the joined film. Report it; cutting it is the owner's call.
