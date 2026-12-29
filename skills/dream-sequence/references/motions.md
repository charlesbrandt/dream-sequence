# The motion index

Read when a story needs a character to move, or after building a movement.

```bash
~/dreams/toolkit/motions.py cat knead       # all words must match
~/dreams/toolkit/motions.py --skeleton biped --status used
~/dreams/toolkit/motions.py --show cat-walk
~/dreams/toolkit/motions.py --facets        # the words already in use
~/dreams/toolkit/motions.py --check         # after editing a card
```

When no card fits, search the local mocap catalogue (CMU, 100STYLE, ACCAD; about
3,700 permissively licensed BVH clips in `~/dreams/motion-library/`, outside git)
before going to the web or capturing something new:

```bash
~/dreams/toolkit/motion_library.py wave          # prints paths, lengths, descriptions
```

## The axes

Both tools search on the same axes, defined with their vocabulary in
`toolkit/dreamkit/motion_axes.py`:

| Axis | Answers | Examples |
|---|---|---|
| `action` | what | walk, sit, rise, pick-up |
| `manner` | how | tired, drunk, sneaky, proud |
| `direction` | which way | forward, backward, left, around |
| `phase` | which part of it | start, stop, transition, cycle |
| `interaction` | with what or whom | box, stairs, chair, person |

Ask in plain words (`tired walk`) or pin an axis (`--manner drunk`). Results rank
stated by the source, then inferred from its description (`~` in the output), then a
related value (`close to tired: sad`), then clips that do not record the axis at all.
Only a recorded, different value excludes a clip. The inferred values are guesses from
text: look at the clip before promising a manner.

- A search misses a word a story would use: add it to `VOCAB` (same meaning) or `NEAR`
  (worth seeing instead). No rebuild; the axes are read at search time.
- A new source with structure of its own (in folders, filenames, a label file): map it
  in `clip_facets`. One with only descriptions needs nothing.

## Axes for a new clip

```bash
~/dreams/toolkit/motion_classify.py clip.bvh    # prints a proposal, writes nothing
~/dreams/toolkit/motion_classify.py --score     # after changing a threshold
```

It measures hips and feet, so it answers idle/walk/run, direction and start/stop, and
says why it left the rest empty. Manner, interaction and non-locomotion actions (dance,
sit) are not measured. Look at the clip before copying a proposal onto a card: some
dances still come back as a run or as idle. A new skeleton needs its thigh, knee and
leg joint names in `dreamkit/joints.py` (see `motion-capture.md`, Joint names).

### Before changing how it measures

Learned building it, 2026-12-16:

- **Speed does not separate walking from running.** 100STYLE jogs at 1.3 leg lengths a
  second and ACCAD walks at up to 1.9. Height of the feet off the floor is weak too (a
  flat-footed jog has no visible flight). The share of time neither foot is planted
  separated all three sources.
- **A threshold that scores well on one source may be fitting its performer.** The speed
  rule scored 91% on held-out 100STYLE styles and then called ACCAD walks runs. Check
  every change on all three (`--score`, 18 s).
- **Include clips where the right answer is nothing.** Accuracy on walks and runs looked
  fine while our dance came back as a walk. CMU's dances are the standing trap; what
  rejects them is how consistently the body travels one way relative to its facing.
- **Check a physical number on each skeleton** (leg length in cm), not only the labels.
  An FK bug doubled the bones on our captures only: all public scores were fine, and
  our dance abstained for the wrong reason.
- The thresholds were chosen with these sets in view. A new capture of our own is better
  evidence than a better score.

### Not tried yet

- A local vision model on the source video or a preview render, choosing from `VOCAB`,
  for what hips and feet cannot say: sit, kick, wave, interaction.
- Manner by nearest neighbours among the 100STYLE clips, as a suggestion to confirm.

## Putting a clip on a body

To put a catalogue clip on a body, start from
`../scripts/motion-capture/sidebyside.py` (bone maps for CMU and our
own captures; 100STYLE and ACCAD not mapped yet). In the CMU skeleton `Neck`,
`LowerBack` and the shoulders sit at zero offset from their parents: aim a bone at
the next joint with a real offset (`Spine1` at `Neck1`), or the torso folds into the hips.

When retargeting, calibrate the two skeletons with both rest poses facing the same
way, and turn the dancer to the camera afterwards. The other order put one clip's hips
171 degrees backwards, and in stills it passed for a shoulder crease. `sidebyside.py`
prints a hips and chest facing error on every run; read it before showing a render.
CMU's head looks down at zero rotation: calibrate its neck and head from the added
T-pose (frame 0), or the chin buries in the neck. `sidebyside.py` does this and prints
the gaze angle. Look at a face crop too; at full-frame size this is easy to miss.

It is an index only. Code, clips, footage and papers stay where they are; a card
holds a path (from the workspace root) or a URL. It helps a person or agent find
a movement. Nothing reads it at compile or render time.

Accuracy is a choice per moment. A simple, stylised movement (guests sliding in)
can be the better one; the owner likes that. Reach for rigged or captured motion
when the story needs it.

## A card

One file per movement or library, `<id>.md`. A movement built for one project
goes in that project's `motions/` folder (`<collection>/<project>/motions/`);
libraries and anything reusable across projects go in `toolkit/motions/`.
`motions.py` searches both (add `--collection <name>` for a non-open collection). Ids: `cat-walk`,
`human-wave-goodbye`, `lib-<name>`.

```markdown
---
title: Cat walk driven by distance covered
skeleton: [quadruped]     # biped, quadruped, winged, other
subject: [cat]
action: [walk]            # plain verbs, matched first
aka: [stroll, enter]      # words a story might use instead
form: procedural          # procedural, keyframed, mocap, footage, study
status: used              # used (in a piece), tried, untried, wip (not ready to reuse)
license: own              # or the licence name, or unchecked
where:
  - <collection>/<project>/blender/gait.py
# optional, only when true of the movement; leave out what you don't know:
# manner: [playful]   direction: [forward]   phase: [start]   interaction: [stairs]
---

What it looks like, how to reuse it, what is tied to the original scene, and
what it cannot do.
```

- Put every word a story might search for in `action` or `aka`. The notes count
  only when no card matches on its fields, so that "not a walk" does not answer
  a search for `walk`.
- Quote a `title` that contains a colon, or the YAML will not parse.
- Reuse an existing word from `--facets` before adding one.
- Say what the movement is not ("the legs do not step"), so it is not picked for
  the wrong job.
- Give a licence only if it was read at the source, with the date; otherwise
  `unchecked`.
- The toolkit is shareable: never card private work. `--check` refuses a path
  into a private collection, but cannot judge what the text says.
- `status` is about us: a library stays `untried` until one of its clips has
  been run here.

## Refining a movement over time

- One card per movement. `status: wip` until the owner says it is ready to reuse;
  only they move it to `tried` or `used`.
- `where` always points at the current best file. Replace the file in place and
  add a line to `versions` (`{v, date, note}`) saying what changed. Older files
  are in git history; do not keep `-v2` copies beside it.

## Keeping cards true

- A card goes stale as soon as the movement changes. Update it in the same piece
  of work: a new rig, a shot switched to another version, a moved file.
- Point at files that are committed. Other hosts show anything else as
  `(not on this host)`.
- Where the code already states a fact (which version a shot draws), name the
  place instead of repeating the answer.
- Run `--check` and `python3 -m unittest tests.test_motions` after editing.

## What reuse costs

A card finds a movement; it does not make it portable. On 2026-12-13:

- A rigged, scripted movement (`cat-walk`) has its timing in plain numbers and
  can be adapted. It still assumes that character's proportions.
- A movement posed from solid parts inside a shot function is a worked example:
  read it and write it again for the new scene.
- Move code out of a project and into the toolkit when a second story needs it,
  not before.

For libraries, a search summary is not a licence. Open the source page; where it
will not load (CMU's certificate error, Mixamo's 403 on that date), leave
`unchecked`. A pack with free and paid tiers needs the tier checked too.

## The local catalogue on another host

`motion-library/` is outside git (about 9 GB with the archives). To recreate it,
unpack the BVH downloads into one folder per source and run
`toolkit/motion_library.py --build`:

| Folder | From |
|---|---|
| `cmu/` | `https://codeload.github.com/una-dinosauria/cmu-mocap/tar.gz/refs/heads/master`, with `--strip-components=1`. Not by crawling CMU's site, which asks not to be |
| `100style/` | `100STYLE.zip` from Zenodo record 8127870 (the 1.5 GB file, not the labelled one) |
| `accad/<zip name>/` | each BVH zip linked from the ACCAD page on the `lib-accad` card |

Quirks of these three, for anything that reads them in bulk:

- 100STYLE clips have lead-in and tail; `Frame_Cuts.csv` gives the usable frames per
  clip. Its "runs" are mostly slow jogs.
- ACCAD filenames are usable as ground truth (`WalkToStand`, `RunBackwards`), but the
  spelling varies by performer (`Walk2Hop2Walk`, `RunBack`, `C1` and `C01`).
- A CMU description ends with its session's description in brackets, shared by every
  take in the session. Do not label a take from it.

## Sources checked and not added (2026-12-15)

Read these before searching the web for more. Terms can change.

- **AIST++** (dance): annotations are CC BY 4.0, but SMPL rather than BVH, and the
  videos and music have separate terms. The best next candidate for more dance.
- **KayKit Character Animations**: CC0, 150+ game-style clips, FBX and glTF. Not
  refused, only a manual itch.io download. For a more cartoony look.
- **BONES-SEED**: custom gated licence with a company revenue cap. Not permissive.
- **Animals**: CC0 rigged animals with walk and run cycles exist (Quaternius,
  Grab3D), but no permissive animal mocap catalogue was found to download.

## Classifiers checked and not adopted (2026-12-16)

From a web search for something to label motion with; none was downloaded or run.

- **TMR** (github.com/Mathux/TMR), text-to-motion retrieval: the closest fit. Code is
  MIT, licence of the weights not confirmed, and BVH would need converting to its
  skeleton representation.
- **PYSKL** (github.com/kennymckormick/pyskl), skeleton action recognition: code is
  Apache 2, but its usual models are trained on NTU RGB+D, which is research-only.
- **BABEL**: the right kind of action labels, non-commercial research use.
- **Style or manner**: papers such as SMooDi train their own classifier on 100STYLE.
  No confirmed public checkpoint was found, nor an open emotion-from-gait model.
- **NVIDIA TMR-SOMA-RP-v1** (run 2026-12-29 on 90 public clips): below `motion_classify.py`
  on action (17% against 49%) and direction (25% against 73%), and below always answering
  the commonest label (44%, 56%). Better on left against right (84% of 19 clips) and at
  finding walks and runs by text. Not conclusive: its text side was not checked against
  known-good examples, and used a substitute build of its text encoder.
- **MotionGPT3** (captions): not run. Weights are gated on Hugging Face, it needs the SMPL
  model, and its GitHub repo has no licence file.

## Generating and editing movements (under evaluation)

Nothing here is adopted. First look, 2026-12-29, at NVIDIA Kimodo
(github.com/nv-tlabs/kimodo): text plus pose keyframes, hand and foot targets and paths.

- It works on the SOMA skeleton. Its BVH import does not read CMU, 100STYLE, ACCAD or our
  captures, so clips must be retargeted first; its model has no fingers.
- Splicing a generated window back into a capture: pose keyframes hold, but planted feet slide.
  Pin them with leg IK afterwards, and measure sliding and the seams against the original.
- Its text encoder builds on Llama 3 8B, which is gated, and needs about 16 GB of memory.
  Motion generation itself peaked near 1.2 GB of GPU memory.
- One walk with its first and last poses held and no text: keyframes exact after its
  cleanup step, but the arms were held far out for much of the clip.
- With text, the owner judged the renders as looking good. The arms were still wider than
  the source, and the test clip was a poor choice: CMU 46_01 is described as `walk` but
  turns about 260 degrees, while the prompt asked for walking forward.
- **Before testing a generator against a clip, measure its root path** (net turn, start to
  end distance against path length) and write the prompt and constraints to match. A
  description such as `walk` does not say the path curves.
- A straight walk with its end poses held followed the source path within 3-4 cm. A curved
  walk did not: the seeds turned the wrong way and looped, whatever the prompt said. Five
  root waypoints taken from the source fixed it (4-5 cm). **Give path shape as waypoints,
  not words.** A newly drawn path is untried. The arms stayed wider than the source
  (0.28-0.32 m from the hips against 0.19 m).
- A BVH already in SOMA's standard T-pose must be read with `standard_tpose=True`. With
  `False` the figure collapses (head at hip height) and anything scored on it is noise, so
  check head and foot heights after any conversion.

Captured clips stay the masters; a converted or generated clip is a copy.

## Capturing a movement from video

Footage of a person can become a BVH for the library. The pipeline, commands and
traps are in [`motion-capture.md`](motion-capture.md).
