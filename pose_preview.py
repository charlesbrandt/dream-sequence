#!/usr/bin/env python3
"""Stage 3.5: check a pose reference before spending a real render on it.

Runs only ``LoadImage -> <estimator preprocessor> -> SaveImage`` -- no
ControlNet apply, no checkpoint, no KSampler. A render that follows a broken
skeleton looks fine right up until the finished image; this catches the
break at the source in a few seconds, for the preprocessor's own cost
instead of a full ~100s Flux pass.

Found the hard way in ``diagnostic-pose-pg`` (2026-08-15): the reference
photo was an extreme close-up crop with no full body in frame, and
DWPreprocessor produced a handful of disconnected keypoints. The "spider
web" render that resulted was the first visible sign of that, one full
render later -- this script exists so that sign shows up before the render,
not after.

    ./pose_preview.py already-floating --frame 03
    ./pose_preview.py already-floating --image poses/reclined-side.png --estimator dwpose

With ``--frame``, the ``pose:`` block (image/type/estimator/resolution) is
read straight from the matching frame, the same way compile.py would. With
``--image``, nothing is read from any frame -- useful for vetting a candidate
photo before it is even written into frontmatter.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dreamkit import adapters, comfy, frames, imgsize  # noqa: E402
from dreamkit import collections as coll_mod  # noqa: E402

POLL_SECONDS = 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="project name, or collection/project")
    ap.add_argument("--frame", help="read pose: from the frame whose slug contains this")
    ap.add_argument("--image", help="reference photo, project-relative or absolute; "
                                    "overrides --frame's pose.image")
    ap.add_argument("--type", default="openpose", help="ControlNet conditioning category")
    ap.add_argument("--estimator", default="", help="preprocessor choice; "
                                                     "default per --type (see adapters.DEFAULT_POSE_ESTIMATOR)")
    ap.add_argument("--resolution", type=int, default=768,
                    help="preprocessor's own working resolution (default 768)")
    ap.add_argument("--root")
    ap.add_argument("--collection", action="append", default=[])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--comfyui", default=comfy.DEFAULT_URL)
    ap.add_argument("--timeout", type=float, default=120)
    args = ap.parse_args(argv)

    root = coll_mod.workspace_root(args.root)
    try:
        _, proj = coll_mod.find_project(
            args.target, root, include=args.collection, all_visible=args.all)
    except LookupError as exc:
        print(exc, file=sys.stderr)
        return 2

    image = args.image
    pose_type, estimator, resolution = args.type, args.estimator, args.resolution
    if not image:
        if not args.frame:
            print("need --frame or --image", file=sys.stderr)
            return 2
        config = frames.load_config(proj.path)
        scenes = frames.load_scenes(proj.path, args.frame, config=config)
        posed = [s for s in scenes if s.pose.get("image")]
        if not posed:
            print(f"no frame matching {args.frame!r} declares pose: in {proj.name}",
                  file=sys.stderr)
            return 1
        scene = posed[0]
        image = scene.pose["image"]
        pose_type = scene.pose.get("type") or pose_type
        estimator = scene.pose.get("estimator") or estimator
        resolution = scene.pose.get("resolution") or resolution

    estimator = estimator or adapters.DEFAULT_POSE_ESTIMATOR.get(pose_type, "")
    if pose_type not in adapters.POSE_PREPROCESSORS:
        print(f"pose type {pose_type!r} has no preprocessor wired; known: "
              f"{', '.join(adapters.POSE_PREPROCESSORS)}", file=sys.stderr)
        return 2
    if estimator not in adapters.POSE_PREPROCESSORS[pose_type]:
        print(f"estimator {estimator!r} has no preprocessor wired for type {pose_type!r}; "
              f"known: {', '.join(adapters.POSE_PREPROCESSORS[pose_type])}", file=sys.stderr)
        return 2

    local = (proj.path / image).resolve()
    if not local.is_file():
        print(f"no such reference photo: {local}", file=sys.stderr)
        return 2

    dims = imgsize.pixel_size(local)
    if dims:
        print(f"reference photo: {local.name}  {dims[0]}x{dims[1]}")
    else:
        print(f"reference photo: {local.name}  (could not read pixel dimensions)")

    try:
        uploaded = comfy.upload_image(local, url=args.comfyui)
        workflow = adapters.pose_preview_workflow(uploaded, pose_type, estimator, resolution)
        prompt_id = comfy.submit(workflow, url=args.comfyui)
    except comfy.ComfyError as exc:
        print(f"SUBMIT FAILED: {exc}", file=sys.stderr)
        return 2

    print(f"submitted {prompt_id[:8]}… ({pose_type}/{estimator}, resolution {resolution}) "
          "— polling (preprocessor only, should finish in seconds)")

    deadline = time.time() + args.timeout
    job = None
    while time.time() < deadline:
        job = comfy.history(prompt_id, url=args.comfyui)
        if job is not None:
            break
        time.sleep(POLL_SECONDS)
    if job is None:
        print(f"timed out after {args.timeout:.0f}s waiting for the preprocessor",
              file=sys.stderr)
        return 1

    error = comfy.job_failed(job)
    if error:
        print(f"FAILED: {error}", file=sys.stderr)
        return 1

    items = comfy.outputs(job)
    if not items:
        print("job succeeded but produced no output — nothing to inspect", file=sys.stderr)
        return 1

    dest_dir = proj.path / "renders" / "_pose-previews"
    for item in items:
        try:
            path = comfy.fetch(item, dest_dir, url=args.comfyui)
        except comfy.ComfyError as exc:
            print(f"FETCH FAILED: {exc}", file=sys.stderr)
            return 1
        print(f"→ {path}")

    print("\nLook at the skeleton before spending a full render on it: a coherent "
          "figure with connected limbs at roughly the expected pose means the "
          "reference photo is usable. Scattered or collapsed keypoints mean the "
          "photo doesn't show enough of the body for the estimator to work with "
          "— pick a different reference rather than proceeding.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
