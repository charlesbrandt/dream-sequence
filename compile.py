#!/usr/bin/env python3
"""Stage 4: frames + config + cast -> prompts/, one file per frame per engine.

Mechanical. No creative decisions happen here -- if the output is wrong, the
frame text or the adapter is wrong. Commit the result: future you wants the
literal string that was sent, not to re-derive it from a compiler that has since
changed.

    ./compile.py already-floating                      # every frame, flux1dev
    ./compile.py already-floating --model hidream --model flux1krea
    ./compile.py already-floating --frame 03           # one frame
    ./compile.py already-floating --model minimax_h3 \\
        --first-frame renders/03-knee-deep/first.png --length 124
    ./compile.py already-floating --check              # recompile and diff, write nothing

``--check`` is the one to run before approving a gate: it proves the committed
prompts still match the text they claim to come from.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dreamkit import adapters, frames  # noqa: E402
from dreamkit import collections as coll_mod  # noqa: E402
from dreamkit import folkref  # noqa: E402

DEFAULT_MODEL = "flux1dev"


def compile_scene(config: dict, scene: frames.Scene,
                  adapter: adapters.Adapter, args) -> tuple[dict, list[str], list[str]]:
    """Build one workflow. Returns (workflow, problems, warnings).

    A *problem* refuses the frame; a *warning* still compiles it. The
    distinction matters for the class of bug this exists to catch: input that
    is declared, silently discarded, and never seen again -- which produces a
    perfectly good render of the wrong thing.
    """
    width, height = frames.resolve_dims(config, scene)
    overrides = frames.model_overrides(config, adapter.name)
    audio = scene.front.get("audio") or (config.get("audio") or {}).get("bed") or ""

    spec = adapters.Spec(
        slug=scene.slug,
        text=(frames.build_motion_text
              if adapter.kind == "video" and scene.front.get("motion")
              else frames.build_text)(config, scene, model=adapter.name),
        width=args.width or width,
        height=args.height or height,
        seed=frames.resolve_seed(config, scene, args.seed_offset),
        steps=args.steps or overrides.get("steps") or adapter.default_steps,
        cfg=args.cfg or overrides.get("cfg"),
        length=args.length or overrides.get("length") or adapter.default_length,
        fps=args.fps or overrides.get("fps"),
        audio=str(audio),
        first_frame=args.first_frame or "",
        last_frame=args.last_frame or "",
        pose_image=scene.pose.get("image", ""),
        pose_type=scene.pose.get("type", ""),
        pose_estimator=scene.pose.get("estimator", ""),
        pose_weight=scene.pose.get("weight", 0.8),
        pose_resolution=scene.pose.get("resolution", 512),
    )
    warnings = list(scene.warnings)
    if spec.text.negative and not adapter.honors_negative:
        warnings.append(
            f"{adapter.name} has no negative input — these were dropped: "
            f"{spec.text.negative}")
    if spec.pose_image and not adapter.pose_controlnet:
        warnings.append(f"{adapter.name} has no ControlNet wired — pose input dropped")
        spec.pose_image = ""
    elif spec.pose_image and spec.pose_type not in adapters.POSE_PREPROCESSORS:
        warnings.append(
            f"pose type {spec.pose_type!r} has no preprocessor wired — pose input dropped")
        spec.pose_image = ""
    elif (spec.pose_image and spec.pose_estimator
          and spec.pose_estimator not in adapters.POSE_PREPROCESSORS.get(spec.pose_type, {})):
        warnings.append(
            f"pose estimator {spec.pose_estimator!r} has no preprocessor wired for "
            f"type {spec.pose_type!r} — pose input dropped")
        spec.pose_image = ""

    return adapter.build(spec), adapter.validate(spec), warnings


def main(argv: list[str] | None = None) -> int:
    # Every run resolves folk refs fresh: a folk edit between runs must show up
    # in --check as an out-of-date prompt, never as a stale cached string.
    folkref.clear_cache()

    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="project name, or collection/project")
    ap.add_argument("--model", action="append", default=[],
                    help=f"adapter name (repeatable; default {DEFAULT_MODEL}). "
                         f"known: {', '.join(adapters.names())}")
    ap.add_argument("--frame", help="only frames whose slug contains this")
    ap.add_argument("--seed-offset", type=int, default=0,
                    help="shift every unpinned seed, for a variation run")
    ap.add_argument("--steps", type=int)
    ap.add_argument("--cfg", type=float)
    ap.add_argument("--width", type=int)
    ap.add_argument("--height", type=int)
    ap.add_argument("--length", type=int, help="video frame count")
    ap.add_argument("--fps", type=float)
    ap.add_argument("--first-frame", help="project-relative keyframe path (video models)")
    ap.add_argument("--last-frame", help="project-relative end keyframe (H3 fl2va)")
    ap.add_argument("--check", action="store_true",
                    help="recompile and report differences; write nothing")
    ap.add_argument("--root")
    ap.add_argument("--collection", action="append", default=[])
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args(argv)

    try:
        _, proj = coll_mod.find_project(
            args.target, coll_mod.workspace_root(args.root),
            include=args.collection, all_visible=args.all)
    except LookupError as exc:
        print(exc, file=sys.stderr)
        return 2

    try:
        chosen = [adapters.get(name) for name in (args.model or [DEFAULT_MODEL])]
    except KeyError as exc:
        print(exc.args[0], file=sys.stderr)
        return 2

    project = proj.path
    config = frames.load_config(project)
    # Each dreams collection has its own folk collection (dreams-<name>), per
    # docs/design/folk-integration.md -- that default holds for figures a
    # model invents. A project whose cast are characters from an existing
    # book/work instead names the folk collection that already owns them
    # (config.yaml's `folk_collection`, per folk-integration.md's "Who may
    # mint an entity" table) -- agents may not mint there, only reference.
    folk_collection = folkref.folk_collection_for(proj.collection, config)
    try:
        scenes = frames.load_scenes(project, args.frame, config=config,
                                    folk_collection=folk_collection)
    except ValueError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    if not scenes:
        print(f"no frames matched in {project}/frames", file=sys.stderr)
        return 1

    prompts_dir = project / "prompts"
    written, unchanged, differing, refused = 0, 0, [], 0
    # Warnings are grouped by message rather than printed per frame: a project
    # aesthetic produces the same dropped-negative line on every frame, and a
    # warning repeated twelve times is a warning nobody reads.
    warned: dict[str, list[str]] = {}

    for scene in scenes:
        for adapter in chosen:
            workflow, problems, warnings = compile_scene(config, scene, adapter, args)
            label = f"{scene.slug}.{adapter.name}"
            for warning in warnings:
                warned.setdefault(warning, []).append(label)
            if problems:
                for problem in problems:
                    print(f"  REFUSED {label}: {problem}", file=sys.stderr)
                refused += 1
                continue

            text = json.dumps(workflow, indent=2)
            out = prompts_dir / f"{label}.comfy.json"
            current = out.read_text(encoding="utf-8") if out.exists() else None

            if args.check:
                if current is None:
                    differing.append(f"{out.name} (missing)")
                elif current != text:
                    differing.append(out.name)
                else:
                    unchanged += 1
                continue

            if current == text:
                unchanged += 1
                continue
            prompts_dir.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
            print(f"  compiled → prompts/{out.name}"
                  + ("" if current is None else "  (changed)"), file=sys.stderr)
            written += 1

    for warning, labels in warned.items():
        where = labels[0] if len(labels) == 1 else f"{len(labels)} frames"
        print(f"  ! {where}: {warning}", file=sys.stderr)

    unverified = sorted({a.name for a in chosen if not a.verified})
    if unverified:
        print(f"\nnote: no render has ever completed with {', '.join(unverified)} on this "
              "machine — test one frame before anything expensive depends on it.",
              file=sys.stderr)

    if args.check:
        print(f"\n{unchanged} prompt(s) match their source text.")
        if differing:
            print(f"{len(differing)} out of date: {', '.join(differing)}")
            print("run without --check to rewrite them.")
        return 1 if differing or refused else 0

    print(f"\n{written} written, {unchanged} already current"
          + (f", {refused} refused" if refused else ""), file=sys.stderr)
    if written:
        print("compiled prompts are creative output — review and commit them.", file=sys.stderr)
    return 1 if refused else 0


if __name__ == "__main__":
    raise SystemExit(main())
