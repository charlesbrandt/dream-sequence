# Capturing a movement from video

Read when turning footage of a person into reusable 3D motion, or refining a
captured movement. Cards and versions are in `motions.md`.

First done 2026-12-15 on a 16 s phone clip of one person dancing barefoot on a lawn
(`human-dance-freestyle-01`, four versions in a day). The scripts are in
`../scripts/motion-capture/`, as examples: one clip, one person, one capture model so
far, so expect to adjust them.

## The pipeline

`scripts/motion-capture/mocap.py` does the whole run, for one or several people:

```bash
M=~/dreams/toolkit/skills/dream-sequence/scripts/motion-capture
$M/mocap.py run clip.mp4 renders/mocap/clip            # add --submit to queue it and walk away
```

It writes `person-NN.bvh` and `.glb` (left to right as each first appears, one
shared space, floor at z=0), `motions.json` (who is on screen when, warnings) and
`capture/overlay.mp4`. It picks up where it stopped when rerun. Settings for the
render host and job queues are in `mocap.py --help`.

| Option | When |
|---|---|
| `--people N` | most people to track (default 4) |
| `--fov DEG` | the vertical field of view, if known; else a phone's main camera is assumed |
| `--keep-height` | jumps or stairs |
| `--pitch DEG` | the camera's downward tilt, if known; bodies that all lean mean the fit was wrong |
| `--no-feet` | to see the capture without foot pinning |

Test it on open data only, so it can be rerun freely:
`$M/harness.py --submit` renders CMU two-person mocap on clay bodies, runs the
pipeline and scores it against the truth (limb angles, heading, spacing, height,
identity swaps, presence). `python3 -m unittest tests.test_mocap` needs no GPU.
The limits in `score.py` catch breakage; they are not a quality bar. A pass only
covers what is measured (an export with one person's unedited animation passed until
height was scored), so also look at the overlay or a render. For more multi-person
truth, CMU's two-subject trials (18/19, 20/21, 22/23) share one coordinate space.

With several people:

- **Levelling is shared.** One camera tilt for everyone, or distances between
  people change. Then each person's height drift is removed on its own.
- **An empty tracker slot is not an empty pose.** The body model gets the whole
  frame and returns a plausible junk pose. Presence comes from the tracker masks,
  and the pose is held while someone is off screen.
- **One camera guesses depth from body size**, so a smaller person lands too far
  back (55-63 cm at 4 m on the test clips). `scene.py` slides each person along
  their line of sight onto the shared floor, which needs the tilt to be right.
- **Tilt is the weak estimate.** It is fitted from each person's own steps toward
  and away from the camera (0.25 m or more, a cutoff set on one clip). When nobody
  moves in depth it can be 10 degrees out, which leans every body. Pass `--pitch`
  when you know it (a phone held level is 0). On the harness, with the true tilt,
  spacing error was 7-16 cm and limb error about 5 degrees; without it, up to
  49 cm and 8 degrees.
- Hand contacts, between people or on one body, are not solved (`contact.py` is
  still a manual step for one person).
- A moving or zooming camera and cuts are not handled. Split a cut video first:
  `$M/split.py video.mp4 renders/shots --list`, then without `--list`. Each shot is a
  separate capture, so person numbers do not carry over. It does not detect camera
  movement; watch each shot, and cut around the moving parts with `--at`.

The sections below describe the single steps, for refining one capture by hand.

## Long videos

Cut anything over about half a minute into pieces first (`split.py --max 30`).
The converted copy is uploaded to ComfyUI, whose default limit is 100 MB
(`--max-upload-size`); `mocap.py` does not check, and fails with `curl` exit 22.
Raising the limit is not enough: the capture holds every frame in memory at once.

Queue one `mocap.py run ... --submit` per piece in a shell loop. Running the
loop again retries failures and reuses finished captures. A successful capture
removes its own server files; a failed one leaves its folder, with the video
copy, under `~/.cache/dreams-mocap/` on the capture host.

## Joining a long video's pieces

After `split.py --max`, give every piece the same `--pitch` (a rerun reuses the
capture; `$M/tilt.py renders/mocap/shot-???` suggests one from all of them), then `$M/merge.py renders/mocap/merged renders/mocap/shot-???`. It
matches people across each join and writes one BVH each (`--one-person` if there
is only one; it then ignores a stand-in track that teleports, and leaves a join
of over 0.75 m unblended, with a warning). Check that no piece is
missing, or everything after it lands early. A short junk track in a piece can
skew everyone's depth in it (`depth_scale` far from 1 in `motions.json`), which
shows as a large "hips apart" figure at the join.

Read the join lines and look for large frame-to-frame hip steps in the merged
file: they point to pieces worth checking against the overlay. `--split M:SS`
starts a new file at a cut. A cut where the person stays in place may show
nothing in either the motion or a frame-difference check.

A tilt fitted on one piece is unreliable (pieces from one fixed camera came out
0 to 30 degrees apart); use `tilt.py`, and drop a piece that sits at the edge of
its range. `tilt.py` shows how far the pieces agree, not whether they are right.

## What works as input

Whole bodies and feet in frame, steady camera. Spins and a back turned to
the camera were fine. A full turn actively helps: it is what lets `ground.py` tell a
sloping floor from a badly captured leg.

The camera should not move at all, and each file should be one continuous shot. From
reading `scene.py`, not yet from a test: one tilt is fitted for the whole clip and
camera position is taken as fixed, so a pan or dolly ends up in people's paths and
headings, a tilt leans bodies, and a zoom reads as people moving nearer or farther.
Roll is never corrected, so level a crooked video first. Limb poses should suffer
less than positions. Shots from one fixed setup should get the same `--fov` and
`--pitch`.

## The run

From the project folder. Footage and everything made from it stays in the gitignored
`renders/`.

```bash
S=~/dreams/toolkit/skills/dream-sequence/scripts/motion-capture   # wherever this skill lives

# upright, constant 30 fps, no audio, no metadata (GPS)
ffmpeg -i renders/source/clip.mp4 -an -map_metadata -1 -vf "fps=30,scale=540:960" \
  -c:v libx264 -crf 17 -pix_fmt yuv420p renders/source/clip-540.mp4

# capture on a ComfyUI server (export COMFY_URL if it is not local). Try --frames 60 first. Fingers are captured by default, which needs the patched server below (else --no-hands)
$S/sam3d.py renders/source/clip-540.mp4 clip --frames 60
$S/sam3d.py renders/source/clip-540.mp4 clip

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

Both capture scripts hold every bone of the downloaded GLB at its median length for the
clip (`capture.py:hold_bone_lengths`); rotations and the root and hip motion stay as
estimated. It comes before every other step, so `feet.py` pins feet on the final legs.
For a GLB captured earlier, call that function on a copy and rerun the steps after it.
`mocap.py` does not redo a finished capture by itself, so delete its `capture.json` to
get one again. `mocap.py` copies only `capture.py` to the render host, so code that a queued
capture needs has to live in that file. The overlay video and ComfyUI's own BVH still show the lengths as
estimated. `merge.py` joins clips that each have their own median, so lengths can differ
between the joined pieces. On the first clip the refit camera tilt moved by under 3
degrees with the lengths held: look at the levelled result, not only the foot numbers.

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
| An arm shrinks or stretches on a few frames (a forearm to half its length) | the body model estimates limb lengths frame by frame | `capture.py` and `sam3d.py` hold them on download |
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

## Finger refinement needs a patched server

`--hands` crashes on stock ComfyUI (`mat1 and mat2 ... Float and Half`,
Comfy-Org/ComfyUI#16963; still open at v0.50.0, checked 2026-12-29). Patch the server with
this one-line cast, or pass `--no-hands`:

- file: `comfy/ldm/sam3d_body/model/model.py`
- line 393: `prev_to_token(prev_estimate)` becomes
  `prev_to_token(prev_estimate.to(image_embeddings.dtype))`
- in a container, make it a build step that fails if the line has moved, so a rebuild
  keeps it (general recipe: your ComfyUI notes). Drop it once upstream is fixed.

On a 60-frame open clay clip with two people, a whole run took 35-40 s without fingers and
45 s with them. They are on by default all the same, because adding them later means
capturing again from the start. `mocap.py` reuses an older finger-less capture on a rerun
unless `--hands` is given.

## Housekeeping

- A shared render host: check it is free, or queue the job.
- ComfyUI is open to the LAN and keeps what it is given: delete the run's files from
  its `input/` and `output/` afterwards.
- Only the motion may go in the toolkit (`motions/data/`), when the owner has said so
  for that clip. Never the footage, and no pointer to it.

## Joint names

`dreamkit/joints.py` holds one table per skeleton: our captures (MHR, 126 joints plus the
`body_world` root), CMU, 100STYLE, ACCAD, and a 21-joint ACCAD variant. Each maps the file's
own joint name to a SOMA name (kimodo's `somaskel77`, the standard), or to `None` where the
joint is a helper or has no counterpart. Unnamed joints keep their numbers. Nothing is renamed
in any file, and the scripts that used to hard-code numbers (`feet.py`, `fingers.py`,
`retarget.py`, `sidebyside.py`, `to_bvh.py`, `dreamkit/motion_measure.py`) look names up instead.

- `joints.native(skeleton, SOMA name)` gives a file's name; `joints.standard(skeleton, file name)`
  gives the SOMA name. For our captures, `mhr_index` and `mhr_native` also take numbers and
  the bvh or glb form (`joint_NNN`, `bone_NNN`).
- `APPROXIMATE` says where the name is the nearest joint rather than the same one: our capture
  has four spine joints to SOMA's three and one neck joint to two; the other sets have no toe
  end and no fingers.
- `VERIFIED` says how each table was checked: hierarchy, bone lengths against the SOMA T-pose,
  and left against right on every frame (the sign of left minus right against up x toe direction).
  No joint was checked by rotating it. Our finger joints are not named: the captured hands
  are curled, so which finger is which was not checked.
- `tests/test_joints.py` checks the tables' consistency (names, left-right pairs, round trips),
  not the names against the data.
- Only labels: nothing imports Kimodo or SOMA. The reference data was read from the public
  repositories as text (`kimodo/skeleton/definitions.py` and its T-pose BVH), 2026-12-29.

## Retargeting the spine

On MPFB bodies the pelvis, spine and neck copy the capture's turn from rest; limbs are aimed along the
capture's segments. Aiming the spine too gave a humped, arched back (fixed 2026-12-29; `synth.py` and CMU's neck
on 2026-12-31). All of it is in `../scripts/motion-capture/mpfb_motion.py`: fix it there and run
`tests/test_retarget_spine.py`. Check a new body or skeleton by rendering it side-on beside the captured mesh.

## Checking for unnatural poses

`pose_export.py` (inside Blender) writes a rig's rest and posed frames to `pose.npz`; `pose_check.py POSE.npz` reports,
per frame and check, the value, limit, residual and the bones that could absorb it: girdle twist against hips, clavicle
swing and roll, head against chest, joint ranges, arm clearance, jumps. `harness.py` runs it when a case folder has a
`pose.npz`; nothing writes one there yet. No limit is verified at a primary source, and `mirror_rest` flags one CMU
skeleton's own asymmetry. It cannot see a whole-torso heading error: that needs truth.

## Checking for body collisions

`collision.py` (inside Blender, on any animated MPFB rig: `collision.run(mesh, rig)` then `collision.summary(result)`)
reports, per frame, how deep hands and forearms go into the torso, hips, thighs, head and other arm, and one leg into the
other, including pass-throughs between frames (checked at 3 in-between poses per frame, `cfg["tunnel"]="substep"`;
the earlier straight-line rule, `"chord"`, reported pass-throughs that the motion, which curves round the hip, did not
make). A pair fails at 5 or more vertices over 10 mm; 5 mm of contact is allowed.
About 25 s per 120 frames (11 under `"chord"`). Thresholds are proposed, not checked against capture data. Upper arms, feet, hair and clothing
are not checked. It only detects: retargeting onto a body with other proportions still puts hands into the hips.

## Not done yet

- Hand contacts are not re-solved for a new body's proportions.
- Wrists and fingers map onto MPFB `game_engine` (`fingers.py`, used by `retarget.py`;
  2026-12-28). Segment directions match the source joint turns. A `--hands` capture also
  moves finger joints (segments 16-105% of rest length on the first clip), which a
  fixed-length rig drops: about 1 degree mean, 33 worst. Thumb-to-fingertip contacts
  open up (about 1-3.5 cm on that clip) and are not re-solved. `sidebyside.py` still
  leaves fingers alone.
- No other capture model has been benchmarked against this clip.
- A moving camera, stairs or jumps: untried. `floor.py` will pull a jump back to
  the ground (`mocap.py --keep-height` does not).
