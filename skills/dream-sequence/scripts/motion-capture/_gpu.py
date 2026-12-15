"""Cycles on whichever GPU backend this machine has, or the CPU."""
import bpy


def use_best_device(scene):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
        except TypeError:  # backend not in this Blender build
            continue
        prefs.refresh_devices()
        found = [d for d in prefs.devices if d.type == kind]
        if not found:
            continue
        for d in prefs.devices:
            d.use = d.type == kind
        scene.cycles.device = "GPU"
        if kind == "OPTIX":
            scene.cycles.denoiser = "OPTIX"  # the default denoises on the CPU, much slower
        print("rendering on", kind)
        return
    scene.cycles.device = "CPU"
    print("no GPU backend found, rendering on the CPU")
