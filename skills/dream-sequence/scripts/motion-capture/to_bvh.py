"""Write a BVH from a captured GLB.

    blender --background --factory-startup --python-exit-code 1 --python $S/to_bvh.py -- in.glb out.bvh

Use this instead of the BVH ComfyUI writes: as of 0.48.2 that file has a garbled
rest skeleton (Comfy-Org/ComfyUI#16963). Output is in cm, root `Hips`.
"""
import bpy, os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")))
from dreamkit import joints as joint_names
src, dst = sys.argv[-2], sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 30
bpy.ops.import_scene.gltf(filepath=src)
arm = next(o for o in sc.objects if o.type == "ARMATURE")
for b in arm.data.bones:
    if b.name.startswith("bone_"):
        b.name = joint_names.mhr_native(joint_names.mhr_index(b.name), "bvh")
sc.frame_start = int(min(a.frame_range[0] for a in bpy.data.actions))
sc.frame_end = int(max(a.frame_range[1] for a in bpy.data.actions))
# A BVH holds bones only, and the body's travel is animated on the armature
# object. Fold that into the root bone, or the dance happens on a treadmill.
frames = range(sc.frame_start, sc.frame_end + 1)
root = arm.pose.bones[joint_names.mhr_native(0, "bvh")]
world = []
for f in frames:
    sc.frame_set(f)
    world.append(arm.matrix_world @ root.matrix)
for act in bpy.data.actions:
    for layer in act.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for fc in [c for c in bag.fcurves if not c.data_path.startswith("pose.bones")]:
                    bag.fcurves.remove(fc)
arm.matrix_basis.identity()
for f, m in zip(frames, world):
    sc.frame_set(f)
    root.matrix = m
    root.keyframe_insert("location", frame=f)
    root.keyframe_insert("rotation_quaternion" if root.rotation_mode == "QUATERNION" else "rotation_euler", frame=f)
bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.export_anim.bvh(filepath=dst, global_scale=100, frame_start=sc.frame_start,
                        frame_end=sc.frame_end, root_transform_only=False)
