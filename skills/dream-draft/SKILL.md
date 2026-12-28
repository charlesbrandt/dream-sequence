---
name: dream-draft
description: Write the text of a dream project — the concept, the look, the frames, the cast — without touching any rendering machinery. Use when drafting or revising a dream-sequence storyline, adding or editing frames, writing cast descriptions, or setting a project's look. Covers only plain markdown and YAML; picking models, compiling prompts, and launching renders belong to the dream-sequence skill instead.
---

# Writing a dream

**Audience: any model, including a small local one. Follow this literally.**

A dream project is a folder of plain text. You write the text. Something else
turns it into pictures and sound later, and **you do not need to know how, and
must not try.** Every sentence you write is a creative decision; none of it is a
technical one.

If a question in front of you is about a model, an engine, a resolution, a
sampler, a GPU, or a file format — it is not yours. Say so and stop. Everything
in this guide is answerable with words about a scene.

---

## 0. Hard rules — read before writing anything

1. **Write only these four kinds of file**, all inside one project folder:
   `README.md`, `config.yaml`, `frames/NN-slug.md`, `cast/<name>.md` (plus, for
   a folk-backed cast member, an optional `cast/<slug>.yaml` overlay — see §6).
   A frame's `cast:` or `locus:` may also point at a **folk entity**
   (`person:<slug>`, `locus:<slug>`) — those live outside the project entirely.
   You may read one to understand who or where you are describing. You must
   never create, edit, or propose an edit to one. See §5 and §6 for the
   mechanism.
2. **Never create or edit `state.yaml`.** It carries the approval that lets a
   project spend hours of GPU time, and only a human writes it. If you think a
   project is ready for the next phase, *say so in words*; do not write it down.
3. **Never edit anything in `prompts/`, `renders/`, or any `.jsonl` file.**
   Those are machine-written. Editing them corrupts the record of what was made.
4. **Never run a render, a compile, or any command that spends GPU time.** The
   only command you may run is `~/dreams/toolkit/status.py`, which only reads.
5. **Never name a model, a checkpoint, or an engine anywhere in your text** —
   not in prose, not in frontmatter, not in a comment. If a project needs a
   different engine, that is a human's decision recorded elsewhere.
6. **One idea per commit.** Finish a stage, stop, and let it be reviewed. You
   are not trying to reach a finished film in one pass.
7. **Create new projects in the `personal` collection** by default, with
   `origin: original` (or `adaptation`) in `config.yaml`. Use `private` only
   when the creator says so: it is for work they want kept out of the common
   memory. `open` holds toolkit reference examples; never add projects to it
   unless a human says so.
   Dream commits are made under the anonymous `Anima` identity — never under a
   person's name.

---

## 1. Where things are

```
~/dreams/<collection>/<project>/
├── README.md          ← the concept.        YOU WRITE THIS
├── config.yaml        ← the look, globally. YOU WRITE THIS
├── frames/NN-slug.md  ← one scene each.     YOU WRITE THESE
├── cast/<name>.md     ← recurring figures.  YOU WRITE THESE
├── state.yaml         ← phase + approval.   NEVER TOUCH
├── prompts/           ← machine output.     NEVER TOUCH
└── renders/           ← finished pictures.  NEVER TOUCH
```

Start by reading what already exists — `README.md` first, then `config.yaml`,
then the frames in order. A project already has a voice; your job is to continue
it, not to restart it.

```bash
~/dreams/toolkit/status.py        # safe: reads only, tells you what exists
```

---

## 2. The one thing to understand about how this works

Two things become the picture:

- **the prose you write in a frame** becomes the description of the scene;
- **the frontmatter fields** become the modifiers on top of it.

That is the whole model. Write the scene as if describing a photograph to
someone who cannot see it, and put the recurring, structured details in the
fields. Nothing else you write reaches the picture.

**A frame declares only what differs from `config.yaml`.** The project-wide look
is already applied to every frame; repeating it wastes words and pulls the
result around. If the light is the same as the last frame, say nothing about
light.

---

## 3. `README.md` — the concept

A logline, then a few paragraphs. Name the theme and the feeling, **not the
mechanics**. No shot lists here — those are the frames.

You are finished with this file when you can say the logline out loud without
hedging.

```markdown
# <project title>

<One sentence. What happens, and to whom.>

<A paragraph on what it is about underneath — the feeling it should leave.>

<A paragraph on what it must never become — the failure mode. This is the most
useful paragraph in the file; it is what everything downstream resists.>
```

---

## 4. `config.yaml` — the look, set once

Everything here applies to every frame. Set it before drafting frames, so the
frames stay consistent.

```yaml
# <project> — global parameters
# Every frame inherits these unless it overrides.

aspect_ratio: "21:9"          # "16:9" wide, "21:9" cinematic, "1:1" square,
                              # "9:16" tall. A shape, not a size.

aesthetic:                    # 3-5 short phrases. This is the strongest control
                              # you have. Reaches every frame, every time.
  - "35mm film photography"
  - "natural light, overcast-soft"
  - "contemplative, unhurried"
  - "grain present but not heavy"

palette:                      # Notes for humans; guidance, not machinery.
  - "#E8D9B8"  # sun-warmed sand
  - "#3C5560"  # deeper water

audio:
  bed: "ambient field recording, low distant surf, soft wind"
  dynamics: "no music; let silence do the work"

seed: 284719                  # Any number. Keeps results repeatable. Pick one
                              # and leave it alone.

locus: locus:the-long-beach   # optional — the project's default setting, a
                              # folk reference. Any frame's own `locus:`
                              # overrides this one for that frame. See §5.
```

Two warnings:

- **`aesthetic` is load-bearing; `palette` is not.** The phrases in `aesthetic`
  are attached to every single frame. The hex colours are documentation for the
  humans reading the project — describe colour in words too if you want it to
  land (in `aesthetic`, or per frame in `palette_bias`).
- **Do not add a `models:` section, and do not edit one if it is there.** That
  is the engine choice, and it is not yours.

---

## 5. `frames/NN-slug.md` — one scene each

Name files `01-sleeper-at-rest.md`, `02-first-touch.md`, … Two-digit prefix,
lowercase, hyphens. The number is the order, and it also fixes the result's
repeatability — **inserting a frame in the middle shifts every frame after it**,
so append at the end while drafting and renumber deliberately, in one pass, when
the order is settled.

**A story that will grow** (a book adaptation, anything that will gain scenes
between existing ones) should not be numbered 01, 02, 03. Frames sort by file
name, so use `CC-SSS-slug.md` (chapter, then place within it), start each chapter
at 500, and pin `seed:` in every frame (for example `CC*1000 + SSS`). Inserting
250 or 750 then renames nothing and changes no other picture.

### The fields that actually do something

Everything in this table is read and used. **Anything else you invent in
frontmatter is silently ignored** — put it in the prose instead.

| Field | What it is | Example |
|---|---|---|
| `time` | when it is | `mid-afternoon; sun hidden behind high overcast` |
| `camera` | where the camera is and what it does | `wide, static, low to the sand` |
| `lighting` | the light, when it changed | `identical to prior — the sky has not changed` |
| `palette_bias` | the colour drift in this frame | `cooler — the warms receding` |
| `motion` | what moves in a video of this frame, and what the camera does; stills ignore it | `the camera holds still; the cat's tail sways once` |
| `cast` | which figures appear — local names or folk refs | `[sleeper]` or `[person:sleeper]` |
| `locus` | the setting for this frame, a folk reference | `locus:the-long-beach` |
| `audio` | what this moment sounds like | `distant surf, barely present; one gull, far` |
| `cast_overrides` | posture change for one frame only, **local cast only** | see below |
| `cast_checkpoints` | select a named appearance state for a **folk-backed** cast member | see below |
| `seed` | pin this frame's result, ignoring order | `284719` |
| `aspect_ratio` | a different shape, this frame only | `"1:1"` |

Leave a field out entirely when it has not changed. An absent field inherits;
an empty one is noise.

### `cast` and `locus`: a local name or a folk reference

A `cast:` entry is either:

- **a bare name**, e.g. `sleeper` — points at `cast/sleeper.md` in this
  project. Fully yours: create it, write it, edit it freely. See §6.
- **`person:<slug>`**, e.g. `person:sleeper` — an external figure resolved
  from folk at compile time. Its description folds into the frame's `figure:`
  clause automatically; you do not hand-write posture or traits for it, and
  there is no `cast/sleeper.md` to look for. See §6 for what you *can* still
  do for one of these (the rendering-only overlay).

`locus` works the same way, for a setting instead of a figure: `locus:<slug>`
(or a bare slug — it defaults to the `locus:` prefix) resolves from folk and
its description folds into the prompt as `setting: …`, followed by the
locus's own `appearance_text` when it has one (same `## Appearance`
mechanism as a person — a Locus file can carry one too). There is no local
file for a locus at all, in either project or `cast/` — it is folk's, end to
end.

Both are **reference-only**. Use a folk ref exactly as it is given to you in
the project; do not invent a new slug, and do not go looking for a file to
edit when one doesn't exist locally — that absence is the point, not a gap.

A project's refs resolve against one folk collection, or several when
`config.yaml`'s `folk_collection:` is a list (`[birds, characters]`). A slug that
names different entities in two of them is refused.

### The template

```markdown
---
time: mid-afternoon; sun hidden behind high overcast
camera: wide, static, low to the sand — shoreline mid-frame
cast: [sleeper]
audio: distant surf, barely present; one gull, far
---

# 01 — sleeper at rest

A long stretch of empty beach. One figure asleep on warm sand, on their
side, an arm folded beneath the head. The tide is far out — a thin
bright line where wet sand meets water, a hundred paces off. The light is
overcast and even, casting no real shadow. Nothing moves in the frame.
```

The `# NN — title` heading is for humans and is stripped before use. Everything
below it is the scene.

### Writing the prose

- **Describe what is visible, in the order the eye finds it.** Subject, then
  surroundings, then light, then what is absent.
- **Present tense. Plain sentences.** No "we see", no "the camera shows", no
  "this frame depicts". Just the scene.
- **Concrete nouns beat adjectives.** "ribbed sand, a single broken shell" does
  more than "beautiful textured beach".
- **Say what is *not* happening** when stillness matters: "Nothing moves in the
  frame. Not the clouds. Not the gull." This works remarkably well.
- **Check for a known movement before describing a new one:**
  `~/dreams/toolkit/motions.py <words>` (it only reads). Name what the story
  needs; if a card fits, write the movement the way that card describes it.
- **Put video movement in `motion:`.** It replaces the scene description for
  video only, so say what moves, what the camera does and what stays still. A
  still that should *look* like movement ("the water moves around them the way
  cloth moves in wind") still says so in the prose.
- **Two to six sentences.** A frame that needs more is usually two frames.

### What image models get wrong — write around it

Learned the hard way on a picture book (2026-12). Each of
these showed up in real renders from more than one model, so treat them as
defaults to design around, not one-off flukes.

- **They cannot count or divide.** "Two biscuits and a quarter" rendered as
  two biscuits, every time. Describe separate, nameable pieces in separate
  positions: "two whole biscuits side by side, and in front of them one small
  quarter-circle wedge, three pieces in all." Expect to iterate on it.
- **They cannot picture architecture that does not exist.** "A door cut a
  third of the way up, bottom open" produced doors with people walking
  through, misplaced handles, and nothing like the idea. Substitute an object
  they have seen thousands of times and say where the other parts are: "a big
  rectangular hole in the bottom of each door, like an enormous cat door with
  no flap; the knob is high up on the right at adult hand height."
- **Words you want absent still prime the image.** Anything in the prose,
  including a mention in order to rule it out, pulls the picture that way. If a
  frame must not look like cookie baking, do not write "not cookies"; also
  remove the cues that mean it: rolling pins, rounds cut with a glass,
  cookbooks. Keep story-only jokes and asides (README, captions) out of
  `frames/`, `cast/` and `config.yaml` entirely.
- **Phrase fixes positively.** Some engines have no negative prompt at all
  (the compile `!` lines list what was dropped). "Exactly one tail", "the only
  animal in the room", "the floor beside him is bare" work on every engine; a
  `negative_hints` entry works only on some. Use both when the fault is
  known: "two tails", "two cats", "extra tail", "giant cat".
- **Say what size things are relative to each other.** A cat beside people
  came out the size of a person in one engine. Put scale into the cast file's
  `build`: "about the size of a loaf of bread, much smaller than any person."
- **Comparisons shrink better than they enlarge.** "No taller than a teacup",
  with flowers as wide as the figure, gave a clearly tiny child. "The bed is no
  longer than her shoe" did not give a giant one. (One model, Flux Krea, 2026-12.)
- **Hybrid creatures swap parts.** Two invented animals described together in
  one paragraph traded features (the beak moved to the other one). In another
  frame, one description block per creature kept each head where it belonged.
  Give each its own `cast:` entry and list its visible parts.
- **A body that is an object becomes a prop.** "A torso that is a large flat
  playing card" rendered as a person holding a card, on the same model.
- **Extra people in a crowd.** A second child and a teenage-looking heroine went
  away when a crowded frame kept one `figure:` clause and described the others
  once, in the prose. This pulls against the hybrid rule above, so keep
  separate clauses for the figures whose anatomy matters.
- **Put a pane between things that must not share a space.** A pigeon "on the
  ledge" appeared inside with the cat. Write "outside, on the far side of the
  closed glass."
- **A framed portrait of a real-looking face tends to render creepy**, and
  more so when it recurs. Carry an absence with objects instead: an empty
  armchair, a cardigan over its arm, reading glasses on an open book.
- **A figure standing in a doorway reads as menacing** when it is a lone
  adult watching from the shadows. If the scene works without them, leave
  them out of the frame.
- **Group descriptions default to one look.** "Four friends" came out
  uniformly white and middle-aged in both engines. Name every recurring person
  as an individual cast file and put the specifics in the three fields that
  reach the picture: `traits.build` (age, background, skin tone, body),
  `traits.wardrobe`, `traits.hair`. A name alone changes nothing visible, so
  the description must carry it. Then list them by name in each frame's
  `cast:` and use their names in the prose. This is also what keeps each one
  consistent from frame to frame.
- **Say who is NOT there.** A frame with one animal and many people still
  produced a second animal in one engine. State the count in the cast
  override or the prose.

- **A person described twice is drawn twice.** Naming someone in `cast:` and
  describing them again in the prose added extra guests. For a crowded frame,
  list only the animal in `cast:`, describe each person once in the prose, and
  give the total ("exactly five grown adults"). Placing people left to right
  also stops features moving between them, such as two white beards.

Seen on the first round of a well-known-story adaptation (twelve stills, one
model, 2026-12-26), so treat as likely rather than proven:

- **A famous story overrides the description.** A character known for a
  particular hat got that hat although the cast text said otherwise. Keeping
  names out of the prompt is not enough; check such figures first.
- **Several `figure:` clauses bleed into each other.** With three to five cast
  members, wings moved from a creature to a child, and figures were doubled or
  merged.
- **Unfamiliar bodies turn into familiar ones.** A playing-card person became a
  person in card-patterned clothes; a calf-headed turtle became a turtle.
- **"Three inches high" and "grown so large" did not hold.** State size against
  a named object in the same picture.
- **A style named after a tradition brings its furniture.** "Traditional ink
  wash painting" came with fake calligraphy and seals on several frames, on an
  engine with no negative prompt. The likely cause is the wording: name the
  medium and surface ("ink wash on handmade paper") if you do not want them.
- **Several of the same kind of thing come out identical, and a long list of
  different kinds collapses to one.** A gathering of many birds was mostly
  ducks; listening birds were copies of each other. Name few, and give each a
  place and a visible difference.

Seen across four books on one model (Flux Krea, stills, 2026-12-26), one take
each:

- **A story's central odd act gets the ordinary version.** A monkey using its own
  body as the last span of a bridge came out hanging from a pole. Check the
  pivotal frame first.
- **Archers described near monkeys came out as monkeys.** State the species of
  each group ("human archers").
- **A huge fallen head took the look of a cast member in the frame.** Describe
  what it is by visible parts that no person there has.
- **Name the old version of a household object.** A lamp in an ancient hut came
  out as an electric table lamp; write "small clay oil lamp".
- **Print processes held as a style better than paint on a surface.** Linocut and
  two-ink risograph stayed put; "gouache on linen" drifted to oil painting.

### `cast_overrides` — a posture change for one frame

```yaml
cast: [sleeper]
cast_overrides:
  sleeper:
    default: sitting up, weight on one hand
    face: turned away, three-quarters
```

Use this when a figure does something once. If it happens repeatedly, change the
cast file instead.

`cast_overrides` only applies to a **local** cast member. It does nothing for
a `person:<slug>` ref — folk hands back one prose description with nothing
structured to merge an override into. For a one-off posture change on a
folk-backed figure, write it into the frame's prose instead.

### `cast_checkpoints` — a named appearance state for a folk-backed figure

The `person:<slug>` counterpart to `cast_overrides`, and the other half of the
same idea: `cast_overrides` moves a **local** figure for one frame;
`cast_checkpoints` selects which of a **folk-backed** figure's already-written
appearance states applies for one frame. It does not invent anything — it only
picks a name the person file's curator already wrote.

```yaml
cast: [person:jane-doe]
cast_checkpoints:
  person:jane-doe: "age 7"
```

Use this when a folk-backed figure has more than one permanently-true body —
a character at seven and at seventeen, both real, neither superseding the
other (folk's `## Appearance: <name>` sections, `appearance-checkpoints.md`).
Naming a checkpoint here is the entire mechanism: the resolved
`appearance_text` for that cast member becomes the merged state (base traits
plus that checkpoint's overrides), with nothing else to write. Leave the key
out entirely for the base state alone — that is also the correct choice when
a figure has no checkpoints, or when the scene doesn't call for one.

**A name here has to already exist in the person file, or the compile fails
loudly** naming the ref and the checkpoints that do exist — you cannot invent
a checkpoint name any more than you can invent a `person:` slug. If you need
an age- or state-specific detail and don't know whether the person file has a
matching checkpoint, say so in your handback notes; adding one is a folk
person-file edit, a human's call, not this project's.

---

## 6. `cast/<name>.md` — a recurring figure

A cast file describes someone who appears across frames, so you do not repeat
them in every frame's prose.

### The fields that actually do something

Only these five reach the picture, joined in this order:
`posture.default`, `posture.face`, `traits.build`, `traits.wardrobe`,
`traits.hair` — plus `negative_hints`, which lists what the figure must **not**
drift into.

Other fields are useful documentation for humans and are currently not read.
Write them anyway if they help, but do not rely on them landing.

```markdown
---
name: sleeper
identifiability: archetypal    # documentation
reference_weight: light        # documentation

traits:
  build: neutral, plausible, not idealized     # USED
  wardrobe: natural linen, muted earth tones   # USED
  hair: medium length, sand-toned, unstyled    # USED
  age: indeterminate adult                     # documentation
  gender: unmarked                             # documentation

posture:
  default: on their side, one arm folded beneath the head   # USED
  face: obscured by the fold of the arm and the camera angle # USED

negative_hints:                # USED — what to resist
  - beautiful
  - glamorous
  - idealized
  - styled hair
---

# sleeper

<A paragraph on who this is and what they are for in the piece. Human-facing
context — it explains the fields above rather than replacing them.>
```

`negative_hints` is the most underrated field here. Image models drift toward
glamour by default; this is the lever that resists it. Write what you do not
want as plain adjectives.

### A folk-backed figure: `person:<slug>`

When a frame's `cast:` list names `person:<slug>` instead of a bare name, that
figure is not this project's to describe. Its identity lives in an external
folk person file and is resolved at compile time; the resolved description
folds straight into the frame's `figure:` clause. There is no `cast/<slug>.md`
for it, and you do not write one. Read the folk entity's resolved description
if it is given to you, to keep your frame prose consistent with who they are —
but never propose creating or editing the folk person file itself. If a figure
needs to change, that is a human decision made in folk, not here.

**That text goes into the image prompt as written.** A description such as "the
heroine of <famous title>" pulls the picture toward the best-known film or
illustrations. To test or avoid that, keep titles and famous names out of
descriptions and frame prose, and describe what the source leaves open (hair,
clothes) so a model's default does not fill it. Keep a trait you may want to vary
in the cast or person file only, never in frames.

**What "resolved description" actually contains — this is not the same shape
as a local cast file.** folk hands back a person's `bio` plus, when written,
an `Archetype:` line and a `Voice:` line (a Locus: `bio` plus `Genius Loci:`),
**and, as of 2026-08-17, an `appearance_text` string when the person file has
a `## Appearance` section** — folk's own free-labeled physical-description
field (`- skin: …`, `- build: …`, any label the curator chose; landed in folk
2026-08-13, wired into this project's compiler on 2026-08-17). It folds into
the `figure:` clause right after the description, same as everything else
here — nothing to do on your end. **It is still not the same shape as
`traits`/`posture` above**: it is one flat sentence, not five separate
fields, and there is no per-frame `cast_overrides` hook for it (same rule as
`description` — a one-off change goes in the frame's prose). If a folk-backed
figure needs to look a specific way and its `appearance_text` comes back
empty, that is because the person file has no `## Appearance` section yet —
there is nothing this project can do to add one, and nothing to infer. Say so
in your handback notes rather than writing physical description into the
frame's prose as a workaround.

**Landed 2026-08-21:** folk can also carry *concurrently-valid* appearance
states via a `## Appearance: <checkpoint>` heading (e.g. a character at seven
and at seventeen, both permanently true) — `appearance_text` resolves to the
base section by default, or to a named checkpoint's merged state when the
frame's `cast_checkpoints:` names one. See §5's `cast_checkpoints` subsection
for how to use it from a frame. If a figure needs an age- or state-specific
detail and the person file has no matching checkpoint, that is a curation gap
in folk (an unwritten checkpoint), not something this project can add — write
that one detail into the frame's prose instead, the same as any other folk gap.

The one thing that *is* still yours for a folk-backed figure: rendering-only
facts that folk has no reason to care about, like `negative_hints`. Write
those in an optional overlay file, `cast/<slug>.yaml`, keyed by the same slug:

```yaml
# cast/sleeper.yaml — person:sleeper. Identity lives in folk; this is
# rendering-only.
negative_hints:
  - beautiful
  - glamorous
  - idealized
  - styled hair
```

Only `negative_hints` is read from this file today. Nothing in it should
repeat what folk already says — if a fact belongs in both places, it belongs
in folk, not here.

### FAQ: how cast/ actually bridges to folk

Three questions worth answering here directly, since they come up naturally
when drafting:

- **"If I update my folk profile, does drafting inherit it automatically?"**
  Yes, for anything that *is* a folk entity — resolution happens at compile
  time, every time, from whatever the person file currently says. There is
  nothing to keep in sync by hand. It does **not** apply to local
  `cast/*.md` figures (archetypal, single-project ones like the sleeper) —
  those are yours on purpose and folk never touches them.
- **"Can I use folk as a global anchor across projects so we look the same
  everywhere?"** Yes, scoped to a dreams collection: every project sharing
  one dreams collection (e.g. all of `open`, or all of `private` — each has
  its own folk collection, `dreams-open` / `dreams-private`) resolves the
  same person file for the same slug. Ten projects referencing `person:X` in
  the same collection get one consistent description, no copy-paste. A
  project in a *different* dreams collection does not share entities with
  this one — the anchor is per-collection, not global across all of folk.
- **"Does folk store the soul, the shell, or both?"** Both, now. `bio` +
  `Archetype:` + `Voice:` is the soul — identity and interiority, good
  material for atmosphere rather than physical accuracy. `appearance_text`
  (from `## Appearance`, when the curator wrote one) is the shell — build,
  coloring, wardrobe, whatever labels they chose, folded straight into the
  `figure:` clause. A figure with no `## Appearance` section still has no
  shell recorded — that's a curation gap in that person file, not a folk
  limitation, and not yours to fill from here.

---

## 7. Before you hand back

Check every one of these:

- [ ] Every frame's prose reads as a description of something visible.
- [ ] No frame repeats what `config.yaml` already says.
- [ ] Frame numbers are sequential with no gaps, or, in a chapter-based scheme,
      every frame pins its own `seed:`.
- [ ] Every bare (non-`person:`) name in a frame's `cast:` list has a file in
      `cast/`. A `person:<slug>` ref does not — it resolves from folk and has
      no local file, aside from an optional `cast/<slug>.yaml` overlay.
- [ ] You did not create, edit, or propose an edit to anything reached through
      a `person:` or `locus:` reference. Only local `cast/*.md` files (and an
      optional `cast/<slug>.yaml` overlay) are yours to write.
- [ ] No engine, model, or resolution is named anywhere in what you wrote.
- [ ] You did not create or modify `state.yaml`.
- [ ] You did not touch `prompts/`, `renders/`, or any `.jsonl` file.

Then say, in plain words:

1. what you changed, file by file;
2. which frames you think are finished and which are still rough;
3. anything you could not decide and want a human to settle.

**Do not say a project is ready to render.** Readiness is a human's call,
recorded in a file you are not allowed to write. Describing the work honestly is
how you hand it over.

---

## 8. When to stop and pass this to the dream-sequence skill

Hand over — do not attempt it here — as soon as the task involves any of:

- choosing or changing which engine or model a project uses;
- compiling prompts, or anything in `prompts/`;
- starting, watching, or recovering a render;
- approving a phase, or anything in `state.yaml`;
- checking whether a machine has enough memory, or why a render failed.

Those all live in the **`dream-sequence`** skill, which is the operator's guide.
This one is the writer's.

## Summary and look

- Write `summary.md` in the project: one short paragraph telling the story to
  someone who has not read it, ending included. Tell the story, not what the
  frames show or what the adaptation leaves out. The render pages show it at the
  top (without it they fall back to the README's opening).
- For an adaptation, also write `lessons.md` and `passages.yaml` (see
  `dream-sequence`, "Pages for the owner to review").
- For an adaptation of a text, also give it `outline.md` and a "Who's who" in
  `about.md`, so a reader can follow the story without the original (see
  `dream-sequence`, "Story outline and who's-who"; a script drafts both).
- Choose the art style from what the story asks for, and keep it unlike the
  other projects in the collection.
- Where the source does not tie its people to a place or period that fixes how
  they look, give the cast varied looks and state them; a model left to guess
  draws the same ones every time.
- A folk person's description goes into the prompt whole, so keep plot and
  meaning out of it for anyone who will be drawn: looks first, story in the
  project's files.
