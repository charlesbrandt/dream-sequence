# Blockout film: James in 3D

The ten frames of the book as animated 3D shots, about 75 seconds, with
the page text under each picture. The render is silent; the soundtrack versions are made by `../sound/`
(see Sound, below). Shapes are built in Blender from small text files
(`assets/*.shapes`); camera, animation and the pen-and-watercolour finish are
our own code. No video model and no GPU.

```sh
cargo build --release --manifest-path render/Cargo.toml
python3 assets/gen_shapes.py                   # only after changing that file; shapes rebuild on every run
python3 render.py                              # ../renders/blockout/james-blockout.mp4
python3 render.py --stills 0.5                 # contact sheet, about 15 s
python3 render.py --check                      # overlaps only, see below
python3 render.py --shot 06                    # one shot
python3 render.py --shot 06 --pass depth       # or line: control video for a video model
```

Needs Python with numpy and Pillow, Cargo, ffmpeg and Blender 5.3 (`$BLENDER` names the binary if it is not `blender`). A full render, from a clean copy,
took about 11 minutes on a 28-thread desktop (3 of them the overlap check), peaking near 7 GB.
Captions use EB Garamond when installed and fall back to DejaVu Serif.

| File | Holds |
|---|---|
| `assets/*.shapes` | shapes as one-line pipelines (`box(..) \| bevel(..) \| mat(..)`); `cat_torso` and `pillow` are generated |
| `assets/build_shapes.py` | reads them in Blender, writes the GLBs; its docstring lists every operation |
| `lib.py` | asset loading, the cat and people rigs |
| `flat.py` | the layout of the flat in metres; `floorplan.py` draws it |
| `sets.py` | the whole flat as one set, and its set pieces |
| `shots.py` | staging, motion, cameras, lights; one function per frame |
| `collide.py` | the overlap check |
| `blender/` | the rigged, walking James; `.blend` export and reading |
| `render/` | `inkrender`, a dependency-free Rust rasterizer |

`shots.py` follows `frames/*.md` by hand; editing a frame does not change it.

## One flat

All ten shots happen in the same place (the owner's choice, 2026-12-13): a main
room that is both study and living room, a kitchen off it, a hall with a
bedroom and a bathroom off it, and the front door onto the landing and stairs. Each shot calls `the_flat()` and adds actors,
props and a camera, so move walls and furniture in `flat.py` or `sets.py`, not in
a shot. `python3 floorplan.py` writes `../renders/blockout/floorplan.png`; it shows
rooms and furniture, not people or cameras.

Units are metres, Z up, x east, y toward the window. A character faces +X at yaw 0, so yaw -90
faces a camera looking along +Y. A camera's `fov` is the horizontal angle.

No shot goes into the bedroom or bathroom; the hall shots show their shut doors.

- A camera may stand behind a wall: `cut=("shared",)` removes the kitchen wall
  (shot 05), `cut=("south",)` the south wall and the hall (shot 08).
- Once Theo takes the armchair the reading glasses move to the sill and stay
  there, so the flat has moved on by shot 10. The cardigan stays on the arm.
- Renders from before the single flat are in `../renders/blockout/before-flat/`.

## How the shapes are built

Until 2026-12-19 the shapes came from a third-party mesh tool. They now come
from `assets/build_shapes.py`, which runs in Blender and reads the same style
of one-line definitions. All 47 parts kept their names, sizes, colours and
surface patterns, and every mesh is closed (the overlap check needs that).
Differences: bevels are rounder, since Blender honours the segment count, so
furniture edges are softer than in earlier renders, and the pillow top is
thickened straight down. Cones and cylinders keep their segment counts.

- Parts are named by the left-hand side; names starting `_` are helpers.
- The GLB is Y-up; `lib.py` turns it back to Z-up.
- A thin revolved shell (the lamp shade) was a problem for the old tool; the
  shade is a solid cone, and still is.

## Skinned James

Shots 02 and 06 use a skinned James built and animated in Blender: the skin,
skeleton and walk in `blender/rig_james.py` (timing in `blender/gait.py`), the
kneading in `blender/knead.py`, both drawn by our renderer through
`blender/walkcat.py`. `shots.RIGGED` says which shot gets which motion. Frames
are baked to `build/walk/` and `build/knead/` and rebuilt when a source changes;
`james.blend` in each opens in Blender, and a rebake overwrites it, including
hand edits.

Sitting (03, 04, 05, 07, 08, 09) is one still skin from `blender/sit.py`, baked
to `build/sit/`. It has no skeleton: `cat_sitting` in `lib.py` turns the head
and sways the tail. Asleep (01, 10) works the same way: `blender/curl.py` shapes
a ring-curled skin on a flat base, baked to `build/curl/`, and `cat_curled` puts
the head and tail on it and breathes it.

On trial: `JAMES_SIT=posed` draws the sit from the walking skin and skeleton
instead (`blender/sitpose.py`, `blender/pose.py`).
`python3 blender/pose_sheet.py sit,sitpose` shows the two from five sides.

`python3 blender/walk_test.py` renders the walk from the side and prints paw slip.

Every inside door of the flat has its bottom third missing; the front door is
whole (the owner's choice, 2026-12-13). `JAMES_DOOR=arch python3 render.py --shot 02` draws the earlier cat
arch and writes `02-the-doors.arch-door.mp4`.

Blender only rigs here, so the GPU is not used; drawing is on the CPU.

In the second version of the walk (2026-12-13) each paw slid 5-9 mm while flat
on the floor (frames where the heel rolls up are not counted).

What made the first version stiff, found by measuring joint angles per frame:
shoulders and hips fixed to the body, paws leaving and landing at full vertical
speed, no heel roll, and a front leg so nearly straight at rest that the elbow
snapped. The first version's renders are in `../renders/blockout/blender-walk1/`. Peak memory was 6.8 GB; run it under
`systemd-run --user --scope -q -p MemoryMax=8G`.

## Limits

- The face has few expressions in every pose. People are plainer still.
- The finish imitates the book; it is not the look of the Krea stills.
- No sound, although the frames describe it.
- Shot 06 cuts to a close-up of the paws at 5.8 s, which the frame's `motion:`
  text does not ask for. The owner liked the extra shots and camera moves.

## Shots in Blender

All ten shots export, one `.blend` each.

```sh
python3 export_blend.py                        # ../renders/blockout/NN-slug.blend, under a minute
python3 export_blend.py --shot 06              # one shot
python3 draw_blend.py ../renders/blockout/06-making-biscuits.blend   # draw it, Blender edits included
python3 draw_blend.py --all                    # all ten and the joined film
python3 draw_blend.py --compare --all          # against what shots.py stages
```

`draw_blend.py` draws a file with our renderer (`NN-slug.from-blend.mp4`), without
the overlap check. Objects are grouped in collections by thing, and every moving
part, the camera and the lights are keyed on every frame. `shots.py` stays the
source: a re-export overwrites the file, so save experiments under another name.

- What is rigged: only James in shots 02 and 06, where his head follows the baked
  motion, not the rig. The sitting and sleeping bodies are one mesh per coat
  colour with no skeleton. The people are separate solid parts, each with its
  own keys.
- Editing a moving object needs its keys changed or cleared, or they win.
- The cushion's dents (shot 06) show in Blender as shape keys. The drawing takes
  them from the `ink_dents` property instead, so sculpting those shape keys does
  nothing to the picture; edit the cushion's base mesh.
- Blender's own views lack the surface patterns (boards, head stripes) and the
  ink finish, and light the scene only roughly.

## Overlap check

Every render of the film or of a shot first checks every frame for things
passing through each other (`collide.py`), about 3.5 min for the whole film. It
reports each pair with its depth, time and position, and writes
`../renders/blockout/overlaps.json`. A report does not stop the render.

```sh
python3 render.py --check                  # check only; exit 1 if anything overlaps
python3 render.py --stills 0.5 --mark      # colliding parts painted red (at that moment)
python3 test_collide.py                    # known cases
```

- A *thing* is what one `st.entity(...)` block or `@thing` set piece puts down;
  only different things are compared.
- `ALLOWED` in `shots.py` lists intended contacts and built-in joins, each with
  the deepest it may go. Add to it only when the contact is meant.
- Not seen: a thing passing through itself (a tail through its own cat),
  penetration under 1.2 cm (less for thin things), parts under 4 mm thick,
  translucent steam and flour, and the cushion's dents.

Version 1 of the film (2026-12-12) had 96 overlapping pairs; version 2 has none
that the check reports. To write it beside the first:
`python3 render.py --name james-blockout-v2`.

## Shot order

`SHOTS` in `shots.py` is the play order, not the file-name order. Since 2026-12-15 the quiet shot (`03`) plays
before the doors (`02`), so James walks out under the door and the knock follows. Slugs keep their numbers (they
key `book/captions.md` and the frames), so a directory listing is not in playback order. `../sound/cues.py` has
a matching `ORDER`; change both together.

## Sound

`../sound/` lays narration, effects and music on the film, with every time worked out from this code (footfalls
from `blender/gait.py`, `sin` peaks for the knife and dough, guest slide-in times). `mix.py` writes
`../renders/sound/mixes/<version>.mp4`; `page.py` writes `../renders/sound/index.html` to compare them. Method and
lessons: the `comfyui` skill, `references/audio.md`, "Soundtracking a film". If a shot's motion or length changes,
update `sound/cues.py` too, or the sounds drift off the picture.
To put the sound on a newer render of the same shots (same lengths and order): `python3 ../sound/mix.py --film
../renders/blockout/james-blockout-vNN.mp4`; the mixes get a `-vNN` suffix. The stretched read-aloud films are
re-rendered with `python3 ../sound/readaloud.py <name>` instead.
