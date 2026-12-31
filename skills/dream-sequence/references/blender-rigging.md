# Blender: rigging, animating and baking for a blockout film

Read before building a skinned character or a held pose in Blender for a
blockout film. The worked code is in `examples/james-and-the-biscuits/blockout/blender/`
(`rig_james.py`, `knead.py`, `sit.py`, `gait.py`, `walkcat.py`).

## Running Blender headless

```bash
blender --background --factory-startup --python-exit-code 1 --python script.py -- ARGS
```

- Without `--python-exit-code 1` a failed script still exits 0.
- `--factory-startup` keeps personal preferences and add-ons out of the result.
- Script arguments are what follows `--` in `sys.argv`.
- Blender's Python is its own; import only what it ships (numpy is there).
- A script that saves a `.blend` overwrites hand edits; say so in its docstring.
- Cap memory on a machine with no swap (`systemd-run --user --scope -p MemoryMax=10G ...`)
  so a runaway job dies alone instead of taking the session with it.
- **Measure motion, do not judge it from stills.** Print per-frame positions and angles
  from the script; stills hid a walk that skated and a head that bobbed. The person who
  owns the film judges motion: render a before/after video for each change and keep the
  previous version's files.

## Rigging and motion

From the cat in the worked example (2026-12-13, Blender 5.3.1).

## Building a skinned character from a script

- Skin: overlap balls, capsules and lofts in one bmesh, then `voxel_remesh` and
  a smooth modifier. One continuous surface, about 30k vertices for a cat at a
  4 mm voxel.
- Automatic weights (`parent_set(type="ARMATURE_AUTO")`) are unreliable on small
  meshes: scale mesh and rig up 10x, bind, scale back, and fail if any vertex
  has no weight.
- Legs: two-bone IK toward an empty at the ankle, locked to one axis, with
  `DAMPED_TRACK` aiming the paw at a second empty.
- Coat colour from rest-pose coordinates, so it moves with the skin.

## A second motion on the same character

Write a new script that imports the skin, skeleton and export functions from the
first (guard its `main()` with `__name__ == "__main__"`) and keys only the new
motion. Put materials and the `.blend` save in a shared function, or the second
file opens uncoloured. Kneading in place needed only the IK targets, a crouch on
the pelvis and a roll on the chest.

## A pose held still

Two ways, both used on the example cat for the sit (2026-12-14). The owner approved the
first and has not judged the second.

- **Build the skin directly in the shape**, no skeleton. Quick. Each pose gets
  its own proportions and its own paint, and nothing can move between poses.
- **Bend the standing rig into it** (`pose.py`, `sitpose.py`). Same body and
  markings in every pose; in film stills it was hard to tell from the first.

Bending a standing rig into a sit:

- State the pose as **where the joints go**. Set each `pb.matrix` from a head and
  a tail position, parents first, `view_layer.update()` after each. Turn off
  `use_connect` (or bones cannot move) and set `inherit_scale = "NONE"`.
- Find a limb's middle joint with a two-bone solve, and hang shoulders and hips
  on the posed chest and pelvis.
- **Print how much each bone stretched.** A target out of reach, or too close,
  shows there first (a neck squashed to 0.6, a forearm pulled to 1.23).
- **The skeleton alone is not the pose.** The folded thigh looked thin until a
  bulge was added on the posed bone. The standing spine was longer than a sitting
  back, and was shortened to 83%.
- Voxel-remesh the bent mesh with the extra shapes, then give each vertex the
  colour of the nearest bent-skin vertex **facing the same way** (KD-tree);
  nearest alone can pick up the belly from inside. The bend without a remesh was
  not looked at.
- Paint drawn by separate rules (leg rings, body stripes) can look fine standing
  and clash once folded. Look at the seams between regions.
- To leave a part out (the tail, staged separately), shorten its joint list to
  one point before building: no skin and no bones, with no edit to the rig script.

## Traps

- **A bone with `use_connect` cannot translate.** Location keys and `Copy
  Location` are ignored with no warning. Disconnect any bone that must move
  apart from its parent (head, shoulder).
- **A leg nearly straight at rest snaps** when its root rises. Keep bend in the
  rest pose, or lower the root while moving.
- Read posed results from the evaluated depsgraph, or constraints are missing.

## A walk that looks like a cat

In the order they mattered:

1. **Plant the feet.** Drive steps by distance covered, hold each paw on one
   spot while it is down. The first walk slid 0.67 m over 0.71 m of travel.
2. **Footfall order** back left, front left, back right, front right, a quarter
   stride apart; about 0.6 of each stride on the floor.
3. **Zero speed at lift-off and touchdown**, forward and up. Roll the heel up
   before the toes leave, fold the paw as it swings.
4. **Slide the shoulders and hips** with each leg and raise them under weight.
   Fixed roots make legs swivel like pegs.
5. **Hold the head still.** Aim neck and head at their own target. Walking cats
   move the head about 1.5 cm vertically and pitch it 3 degrees, and hold it
   actively ([Zubair et al. 2016](https://pmc.ncbi.nlm.nih.gov/articles/PMC4986613/)).
   Riding on the spine it moved 3.5 cm and 9 degrees; this was what the owner
   noticed most.
6. Longer, slower strides read as calmer than quick short ones.

Numbers worth printing for every version: paw slip while flat, the largest
change of each joint angle in one frame, head height and pitch range, and
forward speed per frame.

## Motion libraries

CMU mocap has been run here; a local catalogue of CMU, 100STYLE and ACCAD is searched
with `~/dreams/toolkit/motion_library.py <words>`. Each library has a card, with its licence and what has been read, in the
dream toolkit's motion index: `~/dreams/toolkit/motions.py library`. Add new
sources and movements there.

No cat motion capture was found. Retargeting onto different proportions usually
makes feet slide, so re-plant them afterwards.

## Editing imported or captured animation from a script

From cleaning up a video capture (2026-12-15, Blender 5.3.1, glTF in, glTF and BVH out).
Worked examples: `~/dreams/personal/dancing-in-the-moonlight/capture/`.

- **Set `scene.render.fps` before importing a glTF.** Keys are placed by time, so at
  the factory 24 fps "frame 310" of a 30 fps clip is some other moment.
- **Check whether the armature object is animated**, not just its bones. If it is,
  `matrix_world` differs per frame: an inverse computed once before the loop is wrong,
  and the BVH exporter drops that motion entirely. Bake it into the root bone first.
- **The BVH importer starts at frame 1**; the same clip from glTF starts at 0.
- **Actions are slotted.** F-curves are under
  `action.layers[].strips[].channelbags[].fcurves`.
- **To move a hand or foot on existing motion**, solve two-bone IK per frame on top of
  the pose and key the two bones. Cap the reach just short of straight or the knee
  snaps; for a foot, restore the ankle bone's rotation afterwards.
- **Solve a correction as a curve over time.** Measuring and fixing each frame
  independently turns measurement noise into jitter.

## Human bodies and retargeting (MPFB2)

MPFB (MakeHuman for Blender, CC0 assets) is installed from extensions.blender.org:
`blender --online-mode --command extension install --enable mpfb`. It runs headless:

```python
addon_utils.enable("bl_ext.blender_org.mpfb", default_set=True)
from bl_ext.blender_org.mpfb.services.humanservice import HumanService as H
from bl_ext.blender_org.mpfb.services.targetservice import TargetService as T
macro = T.get_default_macro_info_dict() | dict(gender=1.0, height=.95, weight=.85)
mesh = H.create_human(macro_detail_dict=macro)     # sliders are 0..1; age .17 is a child
H.add_builtin_rig(mesh, "game_engine")             # pelvis, thigh_l, upperarm_r, ...
```

Retargeting onto it needed a bone map and, per bone, the source's world rotation times
a fixed offset that aligns the two rest directions. See `retarget.py` in the folder
above. Re-pin planted feet afterwards; different legs make them slide again.

**The shared code is `../scripts/motion-capture/mpfb_motion.py`** (2026-12-31): skeleton maps, rest-pose
calibration, the spine, neck and head rules, and `apply_bvh`. Fix motion transfer there, not in a caller, and run
`tests/test_retarget_spine.py`, which covers every way in.

From retargeting BVH files (2026-12-15, worked example `sidebyside.py` in that folder):

- **Compute the offsets with both rest poses facing the same way**, and turn the
  character to the camera afterwards. The other order twisted the hips 171 degrees.
- **A rest pose is not necessarily a neutral pose.** CMU's head looks down at zero
  rotation; its neck and head are calibrated from the file's added T-pose.
- **Do not aim a bone at a child with zero offset** (CMU's `Neck` from `Spine1`, and
  `LowerBack` from `Hips`). A map that did so folded the body over (91 degrees of hip
  error) on the first CMU walk.
- **100STYLE's head and neck at zero rotation are not level either**, and each clip opens on a
  T-pose (start a few seconds in, or use `Frame_Cuts.csv`). Its T-pose head reads
  35-50 degrees down, too uneven to calibrate from. Raising neck 27 and head 21 degrees,
  one constant for the library's one skeleton, puts the neutral walk's face 4 degrees below
  level with the neck about 10 degrees over the chest (the source's 19). The old 8 and 17
  put the face 8 below with the neck 30 over the chest, so the head was dropped onto a
  kinked neck (2026-12-31). Deliberately down or up styles keep their direction.
  Measure over the whole clip: the same settings read 29 degrees down over the first 3 seconds
  and 8 over the whole walk.
- **Print facing error against the source, and look at a face crop.** Both bugs
  above were in renders that looked roughly fine as small stills.

## Costumed people from MPFB (2026-12-27)

- **Hair, eyes, skins, shoes are a separate CC0 pack**, `makehuman_system_assets_cc0.zip`
  from `https://files.makehumancommunity.org/asset_packs/makehuman_system_assets/`
  (281 MB). The add-on alone has none. Unpack into what
  `LocationService.get_user_data()` returns, on Blender 5.3
  `<config>/extensions/.user/blender_org/mpfb/data/`, not `<config>/mpfb/`.
- `HumanService.add_mhclo_asset(file, mesh, asset_type=..., subdiv_levels=0)` fits an
  asset and weights it to a rig added first. It also puts a mask on the body hiding
  the covered skin: **removing that mask lets feet show through shoes.** `shoes03`
  includes a sock; delete its vertices above the ankle if the character has stockings.
- Recolour hair by using only the texture's light and dark, times a colour. `bob01`
  and `bob02` hang over one eye.
- The height slider is not in metres: bisect it, measuring the evaluated mesh.
- The pack's clothes are modern. **Period clothes can be generated from each body:**
  copy the faces of a region and push them out (weights come with them), relax the rim
  so hems are even, and remove covered skin only 3 vertex rings inside the edge, or
  gaps open at neck and wrists. A skirt is a loft whose radius in each direction is how
  far hips and thighs reach, weighted pelvis to thighs. A sash hides the waist join.
- **Controls that leave capture alone:** non-deforming IK target, pole and gaze bones
  with constraint influence 0 until wanted; a `DAMPED_TRACK` on the head's forward
  axis is the look-at.
- Look at front, back and face close-ups of **every** character after each change.
  Faults found that way: missing shoes on two of six, hair over eyes, ragged necklines.
