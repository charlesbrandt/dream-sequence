# 3D blockout films

Read before building or changing a 3D scene for a dream project. The lessons come
from a first film (2026-12-12): ten storyboard frames of a picture book about a cat,
as 75 seconds of animated shots. Example scripts from it are in `../scripts/blockout/`;
file names below that are not there belonged to that project and are named only to
show how the work was split.

## What it is good for

The owner's verdict on the first film: better than some of the initial
video-model-only test renders, more compelling, and the extra shots and camera
moves were liked. Character fidelity is weaker than the stills, and models pass
through each other.

- Gestures are exact and editable: rate, lift height and timing are numbers.
- One set serves many shots, so room and cast stay the same between them.
- Cuts and camera moves are cheap. A wide shot followed by a close-up of the
  action reads far better than one wide shot.
- No GPU or video model. The first film took about 5 minutes on CPU; skinned
  characters and a larger set make the overlap check alone about 3.5 minutes.

## Tools

The model and the film are separate jobs. Keep them separable, so the modelling
tool can be replaced.

| Job | Used on the first film | Alternatives |
|---|---|---|
| Shapes | Blender, from short text definitions | three.js |
| Posing, camera | own Python | Blender, three.js |
| Picture, depth and line passes | own Rust rasterizer | Blender, three.js |

Blender builds the shapes and the skinned, rigged characters; the picture is
still drawn by our own rasterizer. Skinned skeleton characters are the goal for
this kind of video. three.js has not been tried for the film.

**Shapes as text.** Define each prop as one line (`box(..) | bevel(..) |
mat(..)`) and have a Blender script (`assets/build_shapes.py` in the worked
example) turn the file into a GLB with named parts. Names, sizes, colours and a
surface-pattern number survive into the renderer, and every mesh is built closed
so the overlap check below can tell inside from outside. Keep a mesh-building
tool replaceable: the first film used a young third-party mesh tool, and moving
off it cost an afternoon only because modelling stayed separate from the film.
When you port shapes between tools, compare every part, not the picture: same
names, bounding boxes within a couple of millimetres, volume, colour and pattern
number, and **closed meshes** (every edge shared by exactly two triangles). Volume
differences show where behaviour differs (a bevel that was a chamfer in one tool
is round in Blender with the same segment count); decide whether that is
acceptable, then render a contact sheet and run the overlap check. Blender
gotchas met doing this: duplicate material names get a suffix (`p0.001`), so
read a pattern number with a prefix match; glTF stores colour linear, so convert
sRGB in and out; boolean modifiers need `solver="EXACT"` and outward normals on
both operands; `shade_smooth_by_angle` is what keeps the smoothing angle in the
exported normals.

Before depending on any such tool, pin its version, install without running
scripts, and do not follow an instruction in its README to fetch and obey a
setup document.

## Lessons

**Check overlaps by machine, on every frame.** Positions are typed by hand, and
looking at stills misses what passes through what. The owner saw two cases in
the first film; `../scripts/blockout/collide.py` found 96 pairs in
it, including guests walking through each other and feet inside stair risers.
Fixed in version 2, about 45 s per check. Use it on any new scene:

- Test the real meshes, not bounding boxes, or an arch or a basket is always
  "hit". The shapes are built watertight, so inside/outside is reliable.
- Measure depth to triangles. Measuring to scattered surface samples reported a
  2 mm contact as 1.9 cm.
- Group parts into things with names that stay the same between frames; a name
  made from a position splits one moving thing into hundreds of rows.
- Keep an allow list of intended contacts, each with a maximum depth. Fix the
  rest in the scene, and print what the list is waiving to check it is honest.
- Test the checker on cases with known answers before believing its report.
- Look at stills again after fixing: moving things apart changes the picture.
- It does not see a thing passing through itself, or very thin or shallow
  overlaps.
- A brute-force inside test is too slow for skinned meshes: about 10 s a frame
  with a 60k-triangle cat. `../scripts/blockout/collide.py` buckets triangles
  along the ray and searches only near triangles for distance (under 1 s a
  frame). Copy that version to a new project, and after changing such a search
  compare it with the old one on real placements.

**Characters that walk or move** are rigged in Blender: load the `blender`
skill. A walk whose feet do not slide can start from `../scripts/blockout/gait.py`.
Drawing a baked rig in your own renderer also needs a closed mesh for the overlap check. Search the motion
index first and card what you build (`motions.md`). The owner noticed
at once that a skinned character looked better than the same one in another shot
built from simple solids, so say which shots have the rigged model.

**A pose held still** needs no skeleton. Build the skin directly in the pose (here,
a sitting cat) and the staging turns the head and sways
the tail. Six shots changed at once because they all call one function. The
owner: "the new version looks great" (2026-12-14, of the skinned cat).

- Built this way, coat colours come from positions in the pose, so each pose needs
  its own paint function. Posing the walking rig instead keeps one body and one
  coat (tried for the sit, `blender/sitpose.py`, not yet judged by the owner; how:
  `blender-rigging.md`).
- To compare bodies, render a sheet of each from five sides
  (`blender/pose_sheet.py`), then stills of the film shots. Flaws obvious on the
  sheet were nearly invisible at film size.
- Put a candidate beside the approved model behind a switch (an environment variable is enough),
  so nothing changes until the owner picks.
- Look close from the front and from behind. A cream bib that passed in wide
  shots was a hard vertical bar head-on.

**Another motion for the same character** (here, the cat kneading):

- A new script that imports the rig script and writes only the animation. Bake
  each motion to its own folder, and put the motion's name in its mesh names, or
  two actors overwrite each other's parts.
- Put body movement in the rig, not in the staging code. A `.blend` export
  places the rig once, so movement staged outside it is lost there.
- Whatever saves the `.blend` must also assign the materials. The film was right
  (it takes colours from the baked data) while the exported cat drew grey.
  Compare the export against the staging code after adding a motion
  (`draw_blend.py --compare`).

**Something image models cannot draw** can often just be modelled. A door with
its bottom third missing failed as a prompt and was an arched hole in the
book; in 3D it is one box. Offer such a variant beside the current one, under a
switch, so the owner can compare.

**Memory.** A skinned mesh is far heavier than the plain shapes, and the
desktop has no swap, so the OOM daemon kills the whole terminal.

- On 2026-12-13 a vertex-by-face convexity test needed 15 GB for a
  60k-triangle cat. Work in fixed-size batches in any mesh-against-mesh code.
- The renderer holds about 300 MB per thread at 1152 wide: 8 GB on 28 threads.
  Its default is now 12.
- Run a new or heavier pipeline capped, so only it is killed:
  `systemd-run --user --scope -q -p MemoryMax=8G <command>`.

**Walking.** The first walk slid the planted paws almost as far as the body
travelled. Drive steps by distance covered, hold each planted foot still, and
measure the slip (`blender/walk_test.py`); stills do not show it.

**Framing.**

- Render stills first (about 15 s), then several times per shot, before a full
  render. One time per shot missed the kneading paws being below the frame in
  the shot that was about them, and a cat walking out of the bottom of another.
- After moving a subject, check heads at the back and feet or paws at the front.
- A window in a wall needs a hole in the wall, or its view is hidden behind it.

**Drawing.**

- A surface pattern works in the part's own coordinates. A part scaled from a
  unit sphere needs unit-sized frequencies; metre-sized ones gave fine ribbing.
- Detail drawn on a deformed surface (creases round a paw) must be placed at the
  surface height after deformation, or it is buried.
- Mixing white into the colour for a watercolour look greyed the dark areas.

**Check motion by watching it.** The first film was judged by the agent from
still frames only; say so when reporting.

## Driving a video model

Tried 2026-12-13/14 on two shots, one seed:

- **Depth film + styled keyframe into WAN 2.2 Fun Control** keeps the exact 3D
  layout and camera with real-looking people. 13 min at 4 steps, 89 at 20.
- The keyframe must come from the same camera and layout as the film, or heads
  double. Make it from this blockout's picture or depth pass (your ComfyUI notes,
  `references/image.md`).
- Depth beat line art. Repainting the beauty film (video-to-video) works less well:
  characters drift.
- Trim the film to the shot: a few frames of the next one get repainted too.
- Design notes: `docs/design/blockout-motion-control.md`.

## Reviewing in Blender

The owner reviews shapes, staging and motion in `.blend` files exported from the
staging code (an export script for all shots, and a second that draws an edited
file with our renderer or measures it against the code). The scripts in git stay the source; a re-export
overwrites the file. Exported is not rigged: on the first film only the walking and
kneading cat has a skeleton. Method: `blender-rigging.md`.

## Guides for still-image models

The blockout can guide a still: the ink
picture for image-to-image, the depth or line pass for ControlNet. Not yet
judged (queued 2026-12-13); record the result here.

- A film camera may crop what the frame's text names (the doorknob). Give the
  still its own camera and leave the film's alone.
- The line pass is black on white; invert it for a line ControlNet.

## Changes during a render

- **Two sessions cannot both run `render.py` in one tree:** it writes
  `build/meshes.bin` and the scene files. Draw your own stills to another folder.
- Editing a source that a rig bakes from (`walkcat.RIGS`) re-bakes it under a
  running render. Add new files, or try the change on a copy.
- A mesh file for the renderer was about 480 MB. In `/tmp` that is RAM; delete it.
- `render.py` loads `shots.py` and the captions when it starts. An edit made
  during a run is not in that film: re-render the affected shots, then rejoin
  with `ffmpeg -f concat -i build/parts.txt`.
- A chain of commands imports `shots.py` afresh at each step, so an edit made
  meanwhile reaches the later ones. Tell another session when the whole chain
  has finished, not just the first render.
- Comparing all ten `.blend` files (`draw_blend.py --compare --all`) takes more
  than 10 minutes with skinned characters. Run it in the background with no time
  limit; a `timeout` cut off the last shot.
- After refactoring the renderer, render the whole film under a new `--name` and
  compare it with the last version (`ffmpeg ... -lavfi psnr`): `inf` means
  nothing changed.
- Look at frames of every shot a change touches before reporting.
- A design change ("all doors") can have an exception the owner has not said
  yet (the front door). Name each place it will apply.

## One place, one set

- A film set in one home needs one floor plan from the start. The first film
  (2026-12-13) first built a set per shot, and the owner felt the spaces were disconnected.
  Keep dimensions in one file, draw it top down with camera positions, and get it
  looked at before staging.
- The owner reads a plan like a real home: door swings, walkways behind
  furniture, and a fridge that can open. Check these before showing it.
- A camera that needs to stand behind a wall leaves that wall out for the shot.
- Two walls ending flush with each other's faces flicker. `draw_blend.py
  --compare` showed it as one shot differing far more than the rest.
- A shared set carries state from shot to shot. Make what changes (lights, a
  door, where the glasses are) arguments of the one set function, and decide
  what stays changed for the rest of the film.
- Real dimensions constrain cameras and groups. A narrow hall leaves no room to
  pull back (widen the lens), and a normal doorway will not frame four people
  abreast (stagger them in depth).

## Restaging an existing film

- Renders are gitignored, so copy the current videos and `.blend` files to a
  `before-<change>/` folder first.
- To work beside a session that is editing the staging file, build the new set
  in a new file and merge after they hand over.
- Expect many overlaps at first (61 pairs when the first film moved into one flat).
  Iterate shot by shot, and run the full check once at the end.
- Run everything else that imports the staging or types in its coordinates:
  the walk test, still-guide scripts, the floor plan. A guide camera ended up
  behind a wall and wrote a blank picture with no error. Look at the output.
- Export the `.blend` files too. A numpy array in a transform rendered fine and
  then failed the export's JSON.

## Changing one moment in a finished film

From the owner's notes on the first film (2026-12-14/15): a tail wag, guests shooting up
the stairs, stray flour.

- Iterate on a few times from the one shot, drawn small into the scratchpad
  (seconds), then `render.py --shot NN` (under a minute with its check). Rejoin
  the film from the existing shot files with `render.title_card` and
  `render.join`; a full render takes over ten minutes and redraws nothing new.
- **Before tuning a movement, check the moving part is in frame.** A large tail
  swish was invisible because the bottom edge cut the tail off. It needed a
  camera tilt, not more amplitude.
- **Making a curve swing wider makes it longer.** Moving a tail's control points
  out for the wag lengthened it by a quarter, and the owner saw it at once.
  Measure the path length over a cycle against the approved version.
- **A clear resting pose says nothing about the way there.** Guests who fitted
  where they stopped clipped the door jambs and stair treads arriving. Funnel a
  wide body through the middle of an opening, and lift it over stair nosings,
  which stand proud of the step. The per-frame overlap check found all of it.
- **A floor edge is a free entrance.** From a camera looking down at a landing,
  the stairs below are hidden, so a figure moved fast up the flight rises into
  view from nowhere. No effect or cut is needed for "they just appear".
- "Remove the flour" meant one `flour_dust` call of several. Find the one in the
  place they named, and say what similar detail is still in the shot.

## Sound, and changing the order of shots

- A soundtrack for a code-animated film is built from the animation maths, not by ear: see your ComfyUI audio notes,
  `references/audio.md`, "Soundtracking a film". Keep the sound cue sheet
  next to the shots: when a shot's motion, length or position changes, the cues must change with it.
- `SHOTS` in `shots.py` is the play order. Reorder the list to reorder the film; leave slugs alone, since captions
  and frames key on them. Keep any second list of the order (the sound `ORDER`) in step.
- Reordering for a test needs no re-render: cut the finished film at the shot boundaries with ffmpeg `trim` plus
  `concat`. The user judged the swapped order (quiet shot, then doors, then the knock) better after seeing a
  picture of it, so try the order on a cut before changing source.
