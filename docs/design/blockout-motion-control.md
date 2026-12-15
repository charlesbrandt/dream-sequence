# Design: 3D blockout for controlled motion

**Status:** 2026-12-12. The 3D half is built for `james`
(`examples/james-and-the-biscuits/blockout/`, see its README): all ten frames as animated shots,
using Sculta for geometry and our own small renderer for camera, motion and
passes, in place of Blender. The video-model half is still untested. Depth and
line passes for shot 06 (864x576, 121 frames) are in
`renders/blockout/` in that project. The text below is the original idea.

## Findings from the first build (2026-12-12)

- The blockout is worth having on its own, not only as control for a video
  model: the owner found the film more compelling than some of the initial
  video-only tests, and liked the extra shots and camera moves.
- Its weak points are character fidelity and models passing through each other.
  An overlap check now runs on every frame (`james/blockout/collide.py`);
  version 2 of the film reports none.
- Sculta (geometry) plus our own renderer did the first film. Since
  2026-12-13 Blender rigs and animates the cat in the doorway shot (see the
  `blender-rigging.md`); three.js remains untried.
- Lessons and cautions about Sculta:
  [`skills/dream-sequence/references/blockout.md`](../../skills/dream-sequence/references/blockout.md).

Ideas for expanding it, none tried: better
rigs for the cat and people; shared sets and characters that other projects can
load; sound from each frame's `audio:` text; the video-model pass below.

## The question

Can a shot's layout and motion be set deterministically in 3D, with a video
model only supplying the drawing style? Editing keyframes by hand, shot by shot,
will not scale.

## What prompted it

`examples/james-and-the-biscuits`, frame `06-making-biscuits`: a cat kneading a pillow.

- WAN 2.2 5B from the still plus motion text: style, room and cast held, but the
  cat looked like he was collapsing into the pillow
  (private notes, not published).
- Paw-up keyframes made with an image-edit model
  (private notes, not published): the first pair lifted the paws far
  too high; a second prompt was needed for a believable low lift. Each pair took
  about 6 minutes plus a human look.
- A keyframe pins the whole picture, so everyone else in it is pulled back to
  their keyframe pose each time.

## The idea

```
scene description (text, in git)
  └─ Blender script, headless → rough geometry, camera, animation
       └─ control video: depth, line or pose pass per frame
            └─ video model: control video + styled still as first frame + motion text
                 └─ clip in the book's style
```

Rough shapes are enough: a cat made of capsules with two hinged paws, figures as
jointed blocks, boxes for the table and cushion. The model paints over them. A
game engine is not needed for offline clips; Blender is scriptable from Python
and runs without a display, so the scene stays text and diffs like the rest of a
project. Changing a paw's lift height becomes editing a number.

## Cheaper alternatives, to beat first

| Approach | Good for | Weak at | Cost per shot |
|---|---|---|---|
| Motion text only | ambient movement | precise gestures | one render |
| Edited keyframes | a few specific poses | rhythm; other figures | minutes of editing plus a look |
| 2D puppet: cut layers, move them in code | small motions in a picture-book style; exact and repeatable | turns, anything revealing a hidden side | cutting and inpainting layers once |
| Filmed reference → depth/pose control | natural motion without modeling | matching our camera and layout | finding or filming footage |
| **3D blockout** | camera moves, several figures, many shots in one set | upfront modeling and rigging | high first shot, low after |

The blockout earns its cost when shots share a set, the camera moves, or figures
must stay consistent across shots. For a single static picture-book page, the 2D
puppet is probably better.

## What is and is not on hand (checked 2026-12-12)

- Blender: 5.3.1 on the desktop since 2026-12-13; not on the render host.
- Video control models: **none installed.**
  - LTX 2.3: `ltx-2.3-22b-ic-lora-union-control-ref0.5.safetensors`, used by the
    `LTX-2.3_ICLoRA_Union_Control_Distilled` example in ComfyUI-LTXVideo.
    Size not checked.
  - MiniMax H3: node `MiniMaxH3FunControlNetApply` is present; the model patch
    (Comfy-Org/MiniMax-H3, `model_patches/minimax_h3_fun_controlnet_union_*`,
    4.2 or 8.4 GB) is not.
- Preprocessors installed: depth, canny, `DWPreprocessor`,
  `AnimalPosePreprocessor`. Blender can render depth and line directly, so a
  blockout needs none of them.
- Memory is the first obstacle. On the render host as of this date H3 is refused by both
  preflight checks, and LTX 2.3 at 864x576x121 ran the box out of memory after
  sampling (private notes, not published). Get a plain LTX clip to
  finish before adding control.
- Toolkit: no LTX adapter. Frames have `pose:` for stills
  ([`pose-conditioning.md`](pose-conditioning.md)), nothing for control video.

Downloads and installs need the owner's approval.

## First experiment

One shot, `james` 06, outside the toolkit (a script under the project's `docs/`):

1. Blockout: camera matched to the Krea still, cushion, a capsule cat with two
   front paws animated on a 1 Hz low lift. Leave the people out, or as static
   blocks.
2. Render a 121-frame depth pass at 864x576, 24 fps.
3. LTX 2.3 with union control, the Krea still as first frame, seed 520923.
4. Compare with the start-frame-only and keyframe runs at the same seed.

Pass if:

- the paws follow the blockout's timing and height;
- the line-and-watercolor style holds for the whole clip;
- the cat does not turn into the capsule shape;
- the people behave no worse than in the start-frame-only run.

Try a line pass as well as depth; a drawn style may follow lines better. Before
building any 3D scene, a filmed clip's depth pass run through step 3 would show
whether the control model keeps the style at all, which is the cheapest thing
that could kill the idea.

## Risks and open questions

- Style drift under control is the biggest unknown.
- A crude blockout may leak its shapes into the picture; control strength and
  start/end percent are the knobs.
- Matching a 3D camera to an already-rendered still is manual. The other order,
  blockout first and then the still generated from its depth (Flux ControlNet
  union is installed), avoids the matching and may suit new projects better.
- Rigging a believable cat is the real modeling cost.
- If it works: does the blockout belong in the project (`blockout/NN-slug.py`),
  with a frame key such as `control: {video, type, strength}`, and does compile
  treat the rendered pass as an input like `first_frame`?
