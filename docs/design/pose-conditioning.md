# Design: posing and positioning as a dreams-side concern

## The question this answers

Where does "what is this figure doing in this specific shot" belong — folk
(identity, persists across everything a person appears in) or dreams (rendering,
scoped to one project)? Raised because ControlNet pose conditioning needs a
pose source and a per-shot strength, neither of which folk has any reason to
hold.

**Answer: dreams, frame-level.** This is not a new decision — it is the same
split `render-robustness-and-fidelity.md` already drew for cast plates ("The
folk question, answered"): folk answers *who this is*; dreams answers *how they
look in this frame*. Posture and pose conditioning are squarely "how they look
in this frame."

## Mechanism

A frame declares a reference photo, how to read it, and how far back to stand:

```yaml
---
time: mid-afternoon; sun hidden behind high overcast
camera: wide, static, low to the sand — shoreline mid-frame
shot: full_body                   # SHOT_TYPES key or free prose; see "Shot type" below
cast: [sleeper]
pose:
  image: poses/reclined-side.png   # project-relative, like first_frame/last_frame
  type: openpose                    # picks the ControlNet conditioning category
  estimator: dwpose                 # which preprocessor node produces it; default dwpose
  weight: 0.8                       # ControlNet strength; default 0.8
  resolution: 768                   # preprocessor's own working resolution; default 512
---
```

`type` travels with the image rather than being a separate field because
ControlNet needs to know *which* conditioning model to run — pose, depth, and
canny are different node graphs from the same union checkpoint. `estimator`
is a second, independent axis: which node produces the `type: openpose`
conditioning image — `openpose` (`OpenposePreprocessor`) or `dwpose`
(`DWPreprocessor`), the latter verified materially better for hand/finger
keypoints (2026-08-14) and the default when a frame doesn't say. `weight`
follows the same precedent as `reference_weight` on cast overlays: a rendering
knob, never something folk or frame prose would hold — its default moved from
`1.0` to `0.8` after `1.0` was found to desaturate renders into a
charcoal/statue look (see "What's implemented" below). `resolution` is the
preprocessor's own internal working resolution, separate from the render
canvas — raising it from `512` to `768` measurably improved small-keypoint
(finger) accuracy in testing.

Shared poses across frames belong in `poses/` at project root, sibling to
`cast/` — reused the way existing `cast/` overlays are reused, rather than
each frame owning a one-off image.

### Shot type

`shot:` is a separate, optional frontmatter field — not nested under `pose:`
— because it matters for any frame, not just posed ones: "so not everything
gets the same distance" (the ask that prompted this). A known key
(`SHOT_TYPES` in `dreamkit/frames.py`: `full_body`, `medium`, `close_up`,
`wide`) expands to a standard framing phrase at compile time; anything else
folds into the prompt verbatim, same as free-text `camera:` prose — it's a
convenience vocabulary, not a closed enum.

When a frame declares `pose:`, `shot:` is checked for consistency
(`_check_pose_shot` in `frames.py`, called from `load_scenes`): unset defaults
to `full_body` with a warning explaining why; anything other than `full_body`
gets a warning that pose conditioning needs the whole reference figure
visible, but still compiles — a warning, not a refusal, same posture as every
other capability check in this pipeline. This directly targets the
compounding cause behind the aspect-ratio incident below: `camera: medium
shot` sat next to a full-body pose reference and nothing caught it. A
structured `shot:` field can be checked; free-text `camera:` prose cannot.

## What's implemented (landed 2026-08-13, extended 2026-08-14)

| Piece | Where |
|---|---|
| Frontmatter parsing: `pose: {image, type, estimator, weight, resolution}`, defaults `type=openpose`, `estimator=""` (adapter default), `weight=0.8`, `resolution=512` | `dreamkit/frames.py` (`_load_pose`, `Scene.pose`) |
| `shot:` frontmatter parsing and `SHOT_TYPES` vocabulary; `_check_pose_shot` consistency guardrail | `dreamkit/frames.py` (`_load_shot`, `_check_pose_shot`, `Scene.shot`) |
| `Spec.pose_image` / `pose_type` / `pose_estimator` / `pose_weight` / `pose_resolution` | `dreamkit/adapters/__init__.py` |
| `Adapter.pose_controlnet` (empty = adapter has no ControlNet wired) | `dreamkit/adapters/__init__.py` |
| `POSE_PREPROCESSORS` — `type` → `estimator` → preprocessor node class_type: `{"openpose": {"openpose": "OpenposePreprocessor", "dwpose": "DWPreprocessor"}}`; `DEFAULT_POSE_ESTIMATOR` picks `dwpose` when a frame doesn't say | `dreamkit/adapters/__init__.py` |
| Conditional ControlNet chain (`LoadImage → <estimator preprocessor> → ControlNetLoader → SetUnionControlNetType → ControlNetApplyAdvanced`, rewiring `KSampler`'s positive/negative) | `dreamkit/adapters/flux.py`, `Flux1Dev.build` only |
| Capability warnings: pose declared on an adapter with no `pose_controlnet`, a `type` with no entry in `POSE_PREPROCESSORS`, or an `estimator` with no entry for that `type` — all warn and drop the pose input rather than emit a broken graph | `compile.py` (`compile_scene`), same pattern as the existing `honors_negative` check |
| Canvas aspect ratio auto-matched to the pose reference's own pixel dimensions (frame `aspect_ratio:` still wins outright); falls back to `config.yaml` with a warning if the reference can't be read | `dreamkit/frames.py` (`resolve_dims`), `dreamkit/imgsize.py` (stdlib PNG/JPEG header reader) |
| Pose-only preview: `LoadImage → <estimator preprocessor> → SaveImage`, skipping ControlNet apply/checkpoint/KSampler entirely, so a reference photo's skeleton can be checked in seconds | `dreamkit/adapters/__init__.py` (`pose_preview_workflow`), `pose_preview.py` |

**Only `flux1dev` honors `pose:` today.** `flux1krea`, `flux2dev`, `zimage`,
and `hidream` all leave `pose_controlnet` unset — the Union ControlNet is
plausible for the Krea fine-tune (same base architecture) but untested, so it
is not claimed. A frame with `pose:` compiled against any of those adapters
gets a `! <n> frames: <adapter> has no ControlNet wired — pose input dropped`
warning from `compile.py --check`, not a silent no-op.

**Only `type: openpose` is wired**, now with two estimators (`openpose`,
`dwpose`). The union model documents `depth`, `canny/lineart/anime_lineart/mlsd`,
`normal`, `segment`, `tile`, `repaint` as valid `SetUnionControlNetType`
values, but none of those preprocessor node chains have been run end-to-end.
Adding one to `POSE_PREPROCESSORS` is a one-line change once it has actually
produced a verified render — see the `comfyui-local` skill's note on why
`flux2dev`/`zimage` carry `verified = False` for the same reason.

**End-to-end verification, `private/diagnostic-pose-safe`, 2026-08-14:** the
first `pose:` frame to go all the way through `compile.py` → `render.py` →
a real ComfyUI render. Confirmed: `shot: full_body` + `pose: {image, estimator:
dwpose, weight: 0.8, resolution: 768}` compiles to the exact node graph
verified by hand during the incident below (`DWPreprocessor` at
`resolution: 768`, `strength: 0.8`, canvas sized from `config.yaml`'s
`aspect_ratio` matching the reference photo); `render.py`'s `prepare()`
correctly uploads a project-relative `poses/*.jpg` reference the same way it
already handled `first_frame`/`last_frame`. This closes out the "nothing has
gone through render.py" gap noted in the previous revision of this doc.

**Canvas aspect ratio now auto-matches the pose reference (landed 2026-08-15).**
The `aspect_ratio` bug below repeated once with a documented interim fix
already in hand (`private/diagnostic-pose-safe`, 2026-08-14) and once more
without it (`private/diagnostic-pose-pg`, 2026-08-15) — the second time, a
project's `config.yaml` still carried an unrelated `"21:9"` default, and
nothing caught it before the render ran. That is the "still no automatic
guardrail" gap this closes: `frames.resolve_dims()` now reads the pose
reference's own pixel dimensions (`dreamkit/imgsize.py`, a stdlib-only
PNG/JPEG header reader — no Pillow dependency) and derives the canvas aspect
ratio from them automatically whenever a frame declares `pose:` and doesn't
set its own `aspect_ratio:`. A frame-level `aspect_ratio:` still wins
outright — this only overrides `config.yaml`'s *project* default, which was
never the right source for a posed frame's canvas shape in the first place.
Falls back to `config.yaml` with a `scene.warnings` entry if the reference
photo's dimensions can't be read (missing file, unsupported format).

A second, independent mitigation landed alongside it: `pose_preview.py`
submits just `LoadImage -> <estimator preprocessor> -> SaveImage` — no
`ControlNetApplyAdvanced`, no checkpoint, no `KSampler` — so the skeleton a
reference photo actually produces is visible in seconds, before committing
to a full render. `diagnostic-pose-pg`'s actual root cause wasn't the aspect
ratio at all: the reference photo was an extreme close-up crop with no full
body in frame, so DWPreprocessor had no coherent skeleton to find and
produced a handful of disconnected keypoints. Nothing in `_check_pose_shot`
or the aspect-ratio fix catches *that* — it's a property of the photo's
content, not its frontmatter or its pixel shape — but a cheap preview render
would have shown the scattered keypoints immediately instead of after a full
Flux pass had already followed them.

## Open questions

- Should `pose_controlnet` extend to `flux1krea`? It shares Flux 1 Dev's
  architecture, so the same checkpoint likely works — untested.
- `depth`/`canny` preprocessors: worth wiring once a project has a concrete
  need — `DepthAnythingV2Preprocessor` or similar for depth, a canny-edge node
  for canny (exact node names not yet confirmed against `/object_info`).
- The stray vertical-line artifact noted in the `comfyui-local` skill's
  ControlNet section — not traced to a cause. Worth a second sample at a
  different `strength` before trusting this past storyboard phase.
- **No automated check that a reference photo actually shows a usable full
  body.** `pose_preview.py` (above) makes this cheap to check by hand, but
  nothing yet flags it automatically the way the aspect-ratio and `shot:`
  checks do. A DWPose/OpenPose preprocessor node can report per-keypoint
  confidence; a `compile.py` check that warns when too few high-confidence
  keypoints come back would catch a bad reference photo (a tight crop, an
  obscured figure) at compile time instead of relying on the preview being
  run by hand. Not yet designed — needs the preprocessor's raw keypoint
  output inspected first, which `pose_preview.py` doesn't currently parse
  (it only downloads the rendered skeleton image).
- **2D pose skeletons don't encode front/back facing.** Both `openpose` and
  `dwpose` estimators give joint *positions* only. A hi-res test render came
  back with the figure facing away from camera even though the reference
  photo faces toward it — nothing in this pipeline disambiguates that from
  the skeleton alone. A prompt phrase like "facing the camera, front view"
  may help probabilistically but isn't guaranteed; not investigated further.
- **Prompt phrasing/token order can shift the resulting pose even with an
  identical control image, seed, and ControlNet parameters.** Found
  2026-08-14 in the end-to-end `render.py` verification above: `shot:
  full_body` folds its phrase in as a separate sentence after `camera:`
  rather than inline within it, and the resulting render — same seed, same
  DWpose/resolution/strength/canvas ballpark as the hand-verified renders —
  drifted from a specific asymmetric stance to a more symmetric wide squat.
  Both results are full-figure, well-formed, and correctly framed; only the
  exact stance differed. Not a bug in the `shot:`/`pose:` mechanism, but a
  reminder that ControlNet's structural guidance is a strong prior, not a
  hard lock — the text conditioning still steers the result, and even
  wording/order changes elsewhere in the prompt can matter. Not investigated
  further.
