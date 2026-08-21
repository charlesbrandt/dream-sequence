# Design: portal frames — a discontinuous world seen through an opening

**Status:** implemented (P1-P5, 2026-08-19) and run live, end to end, against
`books/ten-thousand-doors` frame 02. See `docs/HANDOFF.md`'s 2026-08-19 entry
for what landed where, verification performed, and a bug the live run caught
and fixed. Short version: the mechanism works as designed — a portal frame's
base render is checked automatically, a failing check queues a masked repair,
and the repair visibly changes the masked region every time — but the live
result matches this doc's own "ground and sky resisted the fix differently"
open question below rather than resolving it: two repair attempts changed the
region without reliably landing on every declared element at once, so the run
correctly ended in `needs-review` rather than a false pass. Not yet re-gated
past `test` phase on the strength of this. **Extended 2026-08-20** with
`regions:` (independent sky/ground sub-checks, see "Verify, deterministically"
and "Open questions" below) — live-run-tested again, still `needs-review`, but
the sub-region breakdown points at base-render fidelity (a shed sometimes gets
built around the door despite the frame's prose) rather than the check
mechanism as the actual blocker now.
**Origin:** `ten-thousand-doors` frame 02 — January half through a door
standing alone in a field, the far side meant to be a different world. Three
attempts at a plain txt2img prompt (original wording, then the same wording
reordered to the front of the prompt) both came back with the field
continuing straight through the opening: same grass, same dirt path, same
sky. A fourth attempt — masking just the doorway and re-sampling only that
region — visibly changed the ground plane. This doc is that finding, written
down before it is only in a chat transcript.

## The question this answers

Some frames need two different scenes in one image, sharing one continuous
edge: a doorway, a window, a mirror, a reflection in water. Global text-to-image
prompting cannot reliably produce that discontinuity — see "What was tried"
below — no matter how the far side is worded or where in the prompt it sits.
This doc proposes (1) a declarative way for a frame to say *this region shows
somewhere else*, (2) a cheap deterministic check that catches when a render
didn't honor that, and (3) an automatic repair pass, so a human is not the one
who notices the field leaking through the door and re-runs the job by hand.

## What was tried, and what it cost

All three attempts used the same base composition: a girl half through an open
door standing alone in a field, seed pinned, `flux1dev`, `cfg 1.0`, `guidance
3.5`.

1. **Original wording.** The frame's prose named the far side abstractly —
   "pale sand and a sky the wrong color" — in a single sentence near the end
   of a ~250-word `t5xxl` prompt dominated by two repetitions of "Kentucky
   field" and a long cast-appearance block. Render: field continues through
   the doorway unchanged.
2. **Rewritten and still global.** Rewrote the far side with concrete,
   contrasting nouns ("bare pale sand, no grass, dusty violet sky, the grass
   ends dead at the threshold") tied to `config.yaml`'s existing palette entry
   for "the wrong light, faint, through the doorway" (`#B8A0C9`). Compiled,
   gated (self-gate collection), rendered. Same result: field continues
   through the doorway, and the model additionally added a shed roof over the
   door structure that nothing in the prompt asked for.
3. **Reordered, still global.** Moved the exact same rewritten sentence from
   the end of the prompt to just before the cast-appearance block, to rule out
   token-budget truncation burying it. Submitted directly to ComfyUI
   (bypassing `render.py`, since this was a diagnostic, not a committed
   asset). Same result again, down to the same continuous field. This rules
   out prompt position as the mechanism — whatever is driving the model back
   to a continuous scene is not about where in the prompt the far side is
   described.
4. **Masked, local.** Uploaded the attempt-2 render as a base image, masked
   the doorway's interior opening (roughly the rectangle between the door
   posts, from the lintel to the ground — `440,140` to `750,730` in the
   `1256×840` canvas), and ran a second pass: `VAEEncodeForInpaint` +
   `SetLatentNoiseMask`-equivalent, `denoise 1.0`, same checkpoint, but a
   **short prompt scoped only to the masked region** — no field, no camera
   direction, no repeated aesthetic block, just the far side and the figure.
   First try: ground plane changed (grass gone, a different path texture) but
   sky stayed pale. Second try, after noticing the masked-region prompt had
   inherited the project's `"warm tungsten and overcast daylight"` aesthetic
   phrase — which directly fights "a different world, not daylight" — dropped
   that phrase and raised `guidance` to `5.5`. Ground plane held; sky still
   did not commit to violet. Two tries is not enough to call the sky solved,
   but the ground result alone is a different outcome in kind from all three
   global attempts, which produced zero visible change.

**Reading this:** a single txt2img call is not the right tool for "this
sub-region shows a different scene" — it has a strong prior toward a
continuous, plausible photograph, and text alone does not reliably override
that at any position in the prompt. A masked local pass changes what actually
gets sampled in that region, which is a difference in kind, not just degree.
It is not yet proven reliable (the sky result is still open), but it is the
only lever tried so far that moved the render at all.

**Also worth carrying forward as a standalone finding:** a masked-region
prompt must not blindly inherit the project's full `aesthetic:` list.
`config.yaml`'s aesthetic conflates two things — film format/grain (era,
grain, "not an illustration") and lighting condition (tungsten, overcast) —
and the second one is often exactly what a portal region needs to
*contradict*. This is the same conflation `render-robustness-and-fidelity.md`
Group B1 already named for a different reason (`clip_l`/`t5xxl` double-
printing); B1 landing would remove the manual stripping this doc's mechanism
otherwise needs to do by hand.

## Mechanism

### Declare it — don't infer it

A frame that shows two scenes through one continuous edge gets a `portal:`
block. Inferring this from prose (e.g. scanning for "a different world") would
be guessing at authorial intent from free text; an explicit field is a fact
`compile.py` can check and `render.py` can act on, the same posture as `pose:`
in `pose-conditioning.md`.

```yaml
---
time: same afternoon, the light beginning to shift
camera: closer, low across the grass, the open doorway filling the right of
  frame, tall grass visible on both sides of the door, open sky above it
cast: [person:january-scaller]
shot: medium
portal:
  mask: [440, 140, 750, 730]      # x0,y0,x1,y1 in this frame's own canvas pixels
  palette: wrong light             # a config.yaml palette entry name (see below)
  prompt: >
    Seen through an open doorway: a different world entirely, not a field,
    not daylight. Bare pale sand ground, no grass anywhere, a flat sand
    path. The sky here is a deep dusty violet-grey, no sun, no clouds, dim
    and overcast in an alien way, much darker than the bright field behind
    the viewer.
---
```

`portal.prompt` describes only the far-side environment — not the figure. The
repair pass (below) builds its prompt the same way `build_text` already does
for the base render — format-only aesthetic (no lighting phrase), the same
resolved cast `figure:` clauses, then `portal.prompt` in place of the frame's
full prose — so the character description never has to be duplicated or drift
between the two passes the way it did in the hand-run experiment.

`config.yaml`'s `palette:` entries need names, not just hex-plus-comment, so
`portal.palette` can reference one by name instead of repeating the color
prose:

```yaml
palette:
  - hex: "#D9C9A3"
    name: dry summer field
  - hex: "#B8A0C9"
    name: wrong light
```

(A flat `"#HEX  # comment"` list, today's format, would keep compiling —
same backwards-compatibility posture as B1.)

### Verify, deterministically

After the base render completes, crop the pixels inside `portal.mask` and
compare their dominant color against every named `config.yaml` palette entry.
Pass if the closest match is `portal.palette`; fail if the closest match is
anything else (most often the field/scene palette the portal is supposed to
contradict).

This is pixel math, not a model call — the same instinct as folk's "no LLM in
the rebuild path," applied here to a pass/fail gate rather than a data
pipeline: a check that has to run unattended after every render should not
itself be a probabilistic judgment call. It is also cheap enough to run on
every portal frame without thinking about cost, unlike the render it is
checking.

This check would have caught attempts 1–3 above immediately (dominant color
inside the mask matches "dry summer field," not "wrong light") and would have
correctly passed attempt 4's ground-plane result partially — it does not
distinguish "ground changed, sky didn't"; a real implementation likely needs
to check ground and sky as two separate sub-regions, given tonight's result
split cleanly along that line. Noted under "Open questions."

**Implemented 2026-08-20**, from that open question: `portal:` optionally
carries `regions:` instead of a flat `palette:` — a list of `{name, mask,
palette}`, each its own sub-rectangle inside the outer `mask` (the outer
`mask`/`prompt` still drive the repair pass unchanged; only the check
changed). The whole check fails if any one region does. `portalcheck.check()`
returns one `RegionResult` per region (a flat `palette:` block still checks,
internally, as a single unnamed region — same function, same code path, no
special case). See `docs/HANDOFF.md`'s 2026-08-20 entry for the live-run
result: the split works exactly as designed (sky and ground now report
genuinely different dominant colors and fail independently), but on
`ten-thousand-doors` frame 02 neither region has yet passed on its own
either — both still land on near-side/interior colors, which is new evidence
about *why* rather than a fix for the underlying gap; see "Open questions."

### Repair, bounded

On a failed check, `render.py` queues a second pass automatically: the base
render as the image input, `portal.mask` as the mask, the prompt built as
described above. Re-verify after. Cap at two repair attempts — the number
tried by hand this session — past which the frame is marked `needs-review` in
the manifest rather than looped on indefinitely; a portal that doesn't resolve
in two tries is telling the operator something (mask too small, prompt too
weak, wrong technique for this shot) that a third automatic try won't fix.

Every pass, base or repair, keeps landing in `renders/manifest.jsonl` exactly
as it does today — this is not a new ledger, just new rows in the existing
one:

```json
{"...": "...", "source": "render.py", "phase": "test"}
{"...": "...", "source": "render.py:portal-repair", "phase": "test",
 "repairs": "<prompt_id of the row this corrected>", "portal_check": "fail→pass"}
```

A human skimming the manifest later sees exactly what got corrected and how —
nothing silent, the same "leave a trace either way" rule `render.py`'s own
module docstring already states for crash recovery, extended to cover a
render that succeeded technically but failed the frame's own intent.

## Work order

Each task is independently landable, in dependency order.

**P1. Name `config.yaml` palette entries.** *(files: `dreamkit/frames.py` or
wherever `palette:` is currently read — not yet read into the prompt at all
per `render-robustness-and-fidelity.md` B2, so this is new ground either way)*
Accept both the flat `"#HEX  # comment"` list and a `{hex, name}` mapping.
**Verify:** `portal.palette: wrong light` resolves to `#B8A0C9` for
`ten-thousand-doors`.

**P2. Parse `portal:` frontmatter.** *(files: `dreamkit/frames.py`)* `mask`
(four ints, frame's own canvas pixels), `palette` (name, must resolve via P1),
`prompt` (string). No adapter changes yet — this task only makes the field
visible to `compile.py --check` and `Scene`.
**Verify:** a frame with `portal:` compiles today's way unchanged (the field
is inert until P3/P4 consume it); a frame with a `palette:` name that does not
resolve is a `compile.py` problem (refuses), not a warning — an unresolvable
reference is exactly the class of silently-discarded input this pipeline
refuses elsewhere (`compile_scene`'s docstring).

**P3. Build the repair-pass workflow.** *(files: `dreamkit/adapters/flux.py`,
new `Adapter.build_portal_repair` or similar)* `VAEEncodeForInpaint` +
`SetLatentNoiseMask`-style masked KSampler, reusing the checkpoint/VAE nodes
already in `Flux1Dev.build`. Prompt assembly per "Declare it" above:
format-only aesthetic + resolved cast figures + `portal.prompt`.
**Verify:** manually invoke against `ten-thousand-doors` frame 02 and
reproduce tonight's hand-built result (ground plane changes, same as the
scratch experiment) from the frame's own committed `portal:` block instead of
an ad hoc script.

**P4. The palette-distance check.** *(files: new `dreamkit/portalcheck.py` or
similar, stdlib-only per this repo's own convention — `comfy.py`'s hand-rolled
multipart upload is the precedent)* Crop `portal.mask` from a downloaded
render, compute dominant color (or per the open question below, dominant
colors of ground and sky sub-regions separately), nearest-palette-entry match.
**Verify:** run against attempt 2's saved render (field visible through the
door) and confirm it reports the field palette, not "wrong light."

**P5. Wire verify + bounded repair into `render.py`.** *(files: `render.py`,
`dreamkit/render.py`)* After a portal frame's base render completes: run P4;
on fail, run P3, re-verify, cap at two repairs, `needs-review` past that.
Manifest rows per "Repair, bounded" above.
**Verify:** re-run `ten-thousand-doors` frame 02 end to end with no manual
intervention and inspect the resulting manifest rows and image.

## Open questions for a human

- **Sub-region checks landed (2026-08-20) and confirm the problem is upstream
  of the check, not the check itself.** `regions:` (see "Verify,
  deterministically" above) split frame 02 into independent sky/ground checks
  and re-ran the full base+2-repair loop live. Result: both regions fail on
  every attempt, and the *nearest* match each reports is informative — sky
  keeps landing on "dry summer field" (the near-side grass color, same
  failure the original single-region check already caught) and ground keeps
  landing on "Locke House interior wood" (a dark warm brown), which lines up
  with a visual inspection of the actual repair renders: several of them show
  a shed built around the door despite the frame's explicit "no shed, no
  wall, no roof" prose, and the declared `mask`'s lower portion in that case
  is covering the shed's interior floor/threshold, not the far-side ground at
  all. So the leading suspect has moved: not "one mask blurs two colors
  together" (fixed), but "the base render doesn't reliably keep the doorway
  free of a structure around it," which no amount of sub-region math on a
  mask can fix if the mask itself is no longer sitting on the right pixels
  for a given render. Two candidate next steps, neither tried: (a) fight the
  shed drift directly in frame 02's own prose (same class of fix as the
  2026-08-18 staging fix, just needing to hold under more render attempts),
  or (b) make `portal.mask` adaptive somehow (e.g. detect the doorway
  opening's actual bounds per render) rather than one hand-authored rectangle
  assumed stable across every attempt — (b) is a real departure from
  "declare it, don't infer it" and should not be taken lightly.
- **Mask coordinates are pixel-absolute and hand-authored.** `[440, 140, 750,
  730]` only means anything for this frame's exact canvas size. Fine for one
  frame authored by hand; if portal frames become common, normalized
  (0.0–1.0) coordinates would survive a canvas resize (e.g. from `pose:`'s
  aspect-ratio auto-match, `pose-conditioning.md`) without redoing the mask by
  hand.
- **Denoise and `grow_mask_by` weren't tuned.** Still true after the automated
  run (2026-08-19) — it also used `denoise 1.0` and `grow_mask_by 6` unchanged.
  Worth a real sweep before trusting this past storyboard phase, same posture
  as `pose-conditioning.md`'s note on `weight` needing correction from `1.0`
  to `0.8` after testing.
- **Cast figures overlapping the mask — confirmed fine on the automated run
  too.** Frame 02's mask still covers the girl; the repair prompt built
  automatically by `build_portal_repair_text` (folk-resolved cast, no hand
  transcription) rendered her recognizably in both automatic repair attempts,
  same as the original hand-run. Still untested: a portal mask that only
  *partially* overlaps a figure (an arm crossing the threshold, say), where a
  hard rectangular mask might cut through a character rather than the
  environment cleanly.
- **How many repair attempts is actually reasonable? Two was not enough on
  the live run either** — both automatic attempts changed the region without
  producing a passing check, and the frame correctly landed in
  `needs-review` rather than looping further. That is one more data point
  toward "the cap isn't the bottleneck, the technique per-attempt is" (see the
  ground/sky bullet above) rather than toward raising the cap. Two is still
  not a number derived from anything beyond "what got tried by hand, twice."
  `D1` (`render-robustness-and-fidelity.md`, best-of-N) suggests an alternative
  worth weighing: render N portal-repair variants and pick the best-verified
  one, rather than one repair attempt at a time with a retry cap.
