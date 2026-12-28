# Capturing a movement from video

Read when turning footage of a person into reusable 3D motion, or refining a
captured movement. Cards and versions are in `motions.md`.

First done 2026-12-15 on a 16 s phone clip of one person dancing barefoot on a lawn
(`human-dance-freestyle-01`, four versions in a day). The scripts are in
`../scripts/motion-capture/`, as examples: one clip, one person, one capture model so
far, so expect to adjust them.

## What works as input

One person, whole body and feet in frame, steady camera. Spins and a back turned to
the camera were fine. A full turn actively helps: it is what lets `ground.py` tell a
sloping floor from a badly captured leg.

## The run

From the project folder. Footage and everything made from it stays in the gitignored
`renders/`.

```bash
S=~/dreams/toolkit/skills/dream-sequence/scripts/motion-capture   # wherever this skill lives

# upright, constant 30 fps, no audio, no metadata (GPS)
ffmpeg -i renders/source/clip.mp4 -an -map_metadata -1 -vf "fps=30,scale=540:960" \
  -c:v libx264 -crf 17 -pix_fmt yuv420p renders/source/clip-540.mp4

# capture on a ComfyUI server (export COMFY_URL if it is not local). Try --frames 60 first. --hands needs the patched server, below
$S/sam3d.py renders/source/clip-540.mp4 clip --frames 60
$S/sam3d.py renders/source/clip-540.mp4 clip --hands

cd renders/capture
B="systemd-run --user --scope -q -p MemoryMax=10G blender --background --factory-startup --python-exit-code 1 --python"
$B $S/find_contacts.py -- clip.glb                          # candidates; check against the footage
$B $S/contact.py       -- clip.glb   clip-1.glb left:302-333  # only the approved ranges
$B $S/floor.py         -- clip-1.glb clip-2.glb               # phone tilt, height drift
$B $S/ground.py        -- clip-2.glb clip-3.glb               # sloping ground
$B $S/feet.py          -- clip-3.glb clip-4.glb               # pin planted feet; writes clip-4.plants.json
$B $S/to_bvh.py        -- clip-4.glb clip-4.bvh               # the file that goes in the library
$B $S/feet.py          -- clip-4.bvh --measure clip-4.plants.json   # score the file that ships
```

Then `~/dreams/toolkit/motion_classify.py clip-4.bvh` proposes the card's action,
direction and phase (see `motions.md`).

The order matters. `contact.py` assumes the camera looks along +Y, so it comes before
`floor.py` rotates the motion. `feet.py` comes after `ground.py`, because a hovering
foot is never detected as planted.

To look at it: `preview.py` (front and side, one body) and `retarget.py` (three
different bodies, re-pins their feet; needs MPFB2, and runs without
`--factory-startup`). 16 s renders in a few minutes on the desktop GPU. Capture took
about 6 minutes.

To judge a capture against studio mocap, `sidebyside.py` puts any two BVH clips (ours
or CMU) on the same body in one frame. It prints facing and gaze checks; read them
before showing the render.

## What goes wrong, and how it shows

| Symptom | Cause | Step |
|---|---|---|
| Resting hand hovers 10-15 cm off the body | one camera cannot see depth | `contact.py` |
| Body leans; sinks as it walks toward camera | phone tilted down (24 degrees here) | `floor.py` |
| One foot hovers, and which way flips when they turn around | sloping ground (8 degrees here) | `ground.py` |
| Planted feet skate | per-frame depth noise | `feet.py` |
| Fine as a GLB, dances on a treadmill as a BVH | travel is animated on the armature object, BVH stores bones only | `to_bvh.py` folds it in |
| Fine in playback, explodes when retargeted | ComfyUI's own BVH has a garbled rest skeleton | never ship it; use `to_bvh.py` |
| Bones twice as long in a script of ours, fine in Blender | our BVHs have position channels on every joint, and they are absolute: they replace the `OFFSET`, they do not add to it | read them with `dreamkit/motion_measure.py:read_bvh` and `positions` |
| Character looks hunched, head down, though the torso is vertical | upper chest and neck pitched forward ~27 degrees for the whole dance (first clip; present before any retarget) | measure each spine segment's forward angle in the body's frame, not just pelvis to neck, which read 1 degree. If they want it gone, rotate those bones back by a constant about the hip axis at retarget time, which keeps the bends and sways (`personal/sketches/owl-woman/dance.py`, `UPRIGHT`: 18 chest, 17 neck, 10 head) |

## How to judge it

- **The overlay on the footage flatters everything.** It is drawn from the camera,
  the one angle where depth errors are invisible. Look from the side.
- **Measure what the fix could break.** The first contact fix closed its gap and put
  the fingers 9 cm into the chest with a jerk in the arm. `measure.py` shows both.
- **A perfect score can be the bug.** A detector that calls a slow shuffle "planted"
  glues the foot down, and sliding then reads 0. Read the plant list, and check any
  long plant against the footage.
- **Level the camera, not the dancer.** A tilted phone is removed by rotating the
  whole motion. A slope is removed from under the feet: people stand upright on a hill.
- **Score the file that ships**, not only the one that renders.
- **Show sliding and hovering on a checkered floor**, low camera, before beside after
  at half speed. Both are nearly invisible on plain grey.
- **The owner judges motion**, and catches things the numbers were not asked about.
  Card stays `wip` until they say otherwise.

## Finger refinement on a patched server

`--hands` crashes on stock ComfyUI 0.48.2 (`mat1 and mat2 ... Float and Half`,
Comfy-Org/ComfyUI#16963). Check whether that issue is fixed first. If not, run a
throwaway server with the one line changed; the main one is not touched (general
recipe: your ComfyUI notes):

- file: `/app/ComfyUI/comfy/ldm/sam3d_body/model/model.py`
- line 393: `prev_to_token(prev_estimate)` becomes
  `prev_to_token(prev_estimate.to(image_embeddings.dtype))`
- then `COMFY_URL=http://127.0.0.1:<tunnelled port> $S/sam3d.py ... --hands`

## Housekeeping

- A shared render host: check it is free, or queue the job.
- ComfyUI is open to the LAN and keeps what it is given: delete the run's files from
  its `input/` and `output/` afterwards.
- Only the motion may go in the toolkit (`motions/data/`), when the owner has said so
  for that clip. Never the footage, and no pointer to it.

## Not done yet

- Hand contacts are not re-solved for a new body's proportions.
- Wrists and fingers map onto MPFB `game_engine` (`fingers.py`, used by `retarget.py`;
  2026-12-28). Segment directions match the source joint turns. A `--hands` capture also
  moves finger joints (segments 16-105% of rest length on the first clip), which a
  fixed-length rig drops: about 1 degree mean, 33 worst. Thumb-to-fingertip contacts
  open up (about 1-3.5 cm on that clip) and are not re-solved. `sidebyside.py` still
  leaves fingers alone.
- No other capture model has been benchmarked against this clip.
- More than one person, a moving camera, stairs or jumps: untried. `floor.py` will
  pull a jump back to the ground.
