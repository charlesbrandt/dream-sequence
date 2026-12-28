#!/usr/bin/env python3
"""Stage 5: spend GPU time, and leave a record either way.

Submits **committed prompt files, byte for byte** -- it does not rebuild the
workflow, so what runs is what was reviewed and gated. The only thing it changes
is uploading keyframe images ComfyUI has not seen, which cannot be done ahead of
time.

    ./render.py my-project --phase test --model flux1dev --frame 03
    ./render.py my-project --phase test --model flux1dev        # every frame
    ./render.py my-project --phase test --model flux1dev --dry-run
    ./render.py my-project --reconcile     # close out jobs a crash abandoned

Every run appends to ``<collection>/jobs.jsonl`` the moment a job is queued, so a
crash mid-render leaves a trace instead of nothing. Preflight runs first and
refuses a run that fails it; ``--no-preflight`` overrides that and is recorded in
the ledger, because an override nobody can see later is worse than no override.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import preflight  # noqa: E402
from dreamkit import adapters, comfy, folkref, frames, indexpage, jobs, portalrepair  # noqa: E402
from dreamkit import project as project_mod, render as engine  # noqa: E402
from dreamkit import collections as coll_mod  # noqa: E402
from dreamkit import config  # noqa: E402

# A watcher that stops waiting does not stop the render, so a generous default
# costs nothing. H3 alone runs ~49 min for a test clip and hours for a final.
DEFAULT_TIMEOUT_S = 6 * 3600


def _dur(seconds: float | None) -> str:
    if seconds is None:
        return "?"
    seconds = int(seconds)
    return f"{seconds // 3600}h{(seconds % 3600) // 60:02d}m" if seconds >= 3600 \
        else f"{seconds // 60}m{seconds % 60:02d}s"


def expected_seconds(profile: dict, params: dict) -> int | None:
    """Best matching entry from the profile's measured runtimes.

    Keys look like ``864x480x124@20`` or ``1344x768@20``. An exact match is
    used when present; otherwise the slowest measurement, since guessing low
    makes a normal render look overdue.
    """
    measured = profile.get("typical_runtime_s") or {}
    if not measured:
        return None
    width, height = params.get("width"), params.get("height")
    length, steps = params.get("length"), params.get("steps")
    for key in (f"{width}x{height}x{length}@{steps}", f"{width}x{height}@{steps}"):
        if key in measured:
            return int(measured[key])
    return int(max(measured.values()))


def plans_for(proj: project_mod.Project, model: str | None, frame: str | None,
              phase: str, profiles: dict) -> tuple[list[engine.Plan], list[str]]:
    """Every compiled prompt matching the filters, as submittable plans."""
    prompts_dir = proj.path / "prompts"
    if not prompts_dir.is_dir():
        return [], [f"no prompts/ directory in {proj.path} — run compile.py first"]

    found: list[engine.Plan] = []
    warnings: list[str] = []
    for path in sorted(prompts_dir.glob("*.comfy.json")):
        # <slug>.<model>.comfy.json — the bare <slug>.comfy.json form predates
        # per-engine names and is skipped rather than guessed at.
        stem = path.name[: -len(".comfy.json")]
        if frame and frame not in stem:
            continue
        slug, _, model_key = stem.rpartition(".")
        if not slug:
            warnings.append(f"{path.name}: no engine in the filename — skipped")
            continue
        try:
            adapter = adapters.get(model_key)
        except KeyError:
            warnings.append(f"{path.name}: unknown engine {model_key!r} — skipped")
            continue
        if model and adapter.name != adapters.resolve(model):
            continue

        try:
            workflow = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            warnings.append(f"{path.name}: not valid JSON ({exc.msg}) — skipped")
            continue

        params = engine.workflow_params(workflow)
        found.append(engine.Plan(
            slug=slug,
            model=adapter.name,
            kind=adapter.kind,
            phase=phase,
            workflow=workflow,
            prompt_path=path,
            expected_s=expected_seconds(profiles.get(adapter.profile, {}), params),
        ))
    return found, warnings


def run_preflight(coll, proj, phase: str, model: str | None, args) -> bool:
    """The same checks preflight.py prints, run inline. True when clear."""
    profiles = preflight.load_profiles(Path(__file__).resolve().parent / "model_profiles.yaml")
    profile_key = adapters.get(model).profile if model else ""
    profile = profiles.get(profile_key, {})

    stats = preflight.fetch_stats(args.comfyui)
    snapshot = comfy.snapshot(args.comfyui)
    checks = [
        preflight.check_gate(proj, phase),
        preflight.check_delegation(coll, proj),
        preflight.check_tree(coll),
        preflight.check_comfyui(stats, profile),
        preflight.check_queue(snapshot),
        preflight.check_memory(stats, profile),
    ]
    if profile:
        checks.append(preflight.check_model_files(
            profile, args.comfyui, args.ssh_host or None, args.models_dir))

    width = max(len(c.name) for c in checks)
    for check in checks:
        print(f"  {check.state:4}  {check.name.ljust(width)}  {check.detail}")
    return not any(c.state == preflight.FAIL for c in checks)


def report_reconcile(settled) -> None:
    for outcome in settled:
        detail = f" ({len(outcome.files)} file(s) recovered)" if outcome.files else ""
        if outcome.error:
            detail = f" — {outcome.error}"
        print(f"  {outcome.status:9} {outcome.plan.slug} · {outcome.plan.model}{detail}")


def do_reconcile(coll, args) -> int:
    projects = {p.name: p.path for p in coll.projects}
    try:
        settled = engine.reconcile(coll, projects, url=args.comfyui)
    except comfy.ComfyError as exc:
        print(exc, file=sys.stderr)
        return 2
    if not settled:
        print("nothing to reconcile — no abandoned jobs in the ledger.")
        return 0
    report_reconcile(settled)
    print(f"\n{len(settled)} job(s) closed out.")
    for proj in coll.projects:
        if any(o.plan.slug and (proj.path / "frames" / f"{o.plan.slug}.md").is_file()
               for o in settled):
            write_index(proj.path)
    return 0


def auto_reconcile(coll, args) -> None:
    """Close out abandoned jobs before queueing more work.

    A run that died mid-frame -- a tool-call timeout, a closed laptop -- leaves
    its in-flight job running on the server with nobody collecting the output.
    Two things then go wrong if the next run just starts submitting: the new job
    queues *behind* the abandoned one and waits on a GPU it is also competing
    with, and the frame it is about to redo may be one the server already
    finished. Recovering first fixes both, and the download is free next to a
    re-render.

    Never fatal: an unreachable ComfyUI is preflight's story to tell, with a
    better error than this can give.
    """
    try:
        settled = engine.reconcile(coll, {p.name: p.path for p in coll.projects},
                                   url=args.comfyui)
    except comfy.ComfyError as exc:
        print(f"  ! reconcile skipped: {exc}\n", file=sys.stderr)
        return
    if settled:
        print(f"reconciled {len(settled)} abandoned job(s) from an earlier run:")
        report_reconcile(settled)
        print()


def write_index(path: Path) -> None:
    """Refresh the project page and the all-projects page. A failure never fails a run."""
    try:
        print(f"index: {indexpage.build(path)}")
        print(f"index: {indexpage.build_workspace(path.parent.parent)}")
    except Exception as exc:  # noqa: BLE001 -- the renders matter more than the page
        print(f"  ! index page not written: {exc}", file=sys.stderr)


def partition(plans, manifest_path, project):
    """Split plans into (to render, already done), by `plan_key`.

    The pair is kept rather than filtered so the run can *say* what it skipped.
    A skip nobody sees looks like a bug the next time someone counts frames.
    """
    done = engine.satisfied(manifest_path, project)
    todo, skip = [], []
    for plan in plans:
        row = done.get(engine.plan_key(plan))
        (skip if row else todo).append((plan, row))
    return todo, skip


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="project name, or collection/project")
    ap.add_argument("--phase", choices=project_mod.PHASES,
                    help="the phase this run belongs to; the gate must clear it")
    ap.add_argument("--model", help="only this engine (default: every compiled prompt)")
    ap.add_argument("--frame", help="only frames whose slug contains this")
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S,
                    help=f"seconds to watch one job (default {DEFAULT_TIMEOUT_S}); "
                         "stopping the watch does not stop the render")
    ap.add_argument("--poll", type=float, default=engine.POLL_SECONDS)
    ap.add_argument("--heartbeat", type=float, default=300,
                    help="seconds between 'still going' lines (0 to silence)")
    ap.add_argument("--dry-run", action="store_true", help="list what would be submitted")
    ap.add_argument("--index", action="store_true",
                    help="only rebuild renders/index.html (every run does this itself)")
    ap.add_argument("--reconcile", action="store_true",
                    help="close out ledger jobs whose watcher never came back")
    ap.add_argument("--no-reconcile", action="store_true",
                    help="skip the recovery pass a normal run starts with")
    ap.add_argument("--force", action="store_true",
                    help="re-render frames already complete in the manifest")
    ap.add_argument("--no-preflight", action="store_true",
                    help="submit despite a failing check; recorded in the ledger")
    ap.add_argument("--root")
    ap.add_argument("--collection", action="append", default=[])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--comfyui", default=comfy.DEFAULT_URL)
    ap.add_argument("--ssh-host", default=config.get("ssh_host"))
    ap.add_argument("--models-dir", default=config.get("models_dir"))
    args = ap.parse_args(argv)

    root = coll_mod.workspace_root(args.root)
    try:
        coll, proj = coll_mod.find_project(
            args.target, root, include=args.collection, all_visible=args.all)
    except LookupError as exc:
        print(exc, file=sys.stderr)
        return 2

    if args.index:
        write_index(proj.path)
        return 0

    if args.reconcile:
        return do_reconcile(coll, args)

    if not args.phase:
        print("--phase is required (the gate has to clear it)", file=sys.stderr)
        return 2
    if args.model:
        try:
            adapters.get(args.model)
        except KeyError as exc:
            print(exc.args[0], file=sys.stderr)
            return 2

    # Recovery runs before planning, not after: it can finish a frame this run
    # would otherwise redo, and that changes what there is left to do.
    if not args.dry_run and not args.no_reconcile:
        auto_reconcile(coll, args)

    profiles = preflight.load_profiles(Path(__file__).resolve().parent / "model_profiles.yaml")
    plans, warnings = plans_for(proj, args.model, args.frame, args.phase, profiles)
    for warning in warnings:
        print(f"  ! {warning}", file=sys.stderr)
    if not plans:
        print("nothing to render — no compiled prompt matched.", file=sys.stderr)
        return 1

    manifest_path = proj.path / "renders" / "manifest.jsonl"
    # Loaded even when no frame in this run turns out to be a portal frame --
    # cheap (one YAML read, no folk subprocess) and needed to know which ones
    # are, right after each base render completes below.
    project_config = frames.load_config(proj.path)
    folk_collection = folkref.folk_collection_for(proj.collection, project_config)
    if args.force:
        todo, skipped = [(plan, None) for plan in plans], []
    else:
        todo, skipped = partition(plans, manifest_path, proj.path)

    print(f"render: {coll.name}/{proj.name} → {args.phase}  ·  {len(todo)} job(s)"
          + (f", {len(skipped)} already done" if skipped else "") + "\n")
    for plan, row in skipped:
        print(f"  skip  {plan.slug} · {plan.model} — rendered {str(row.get('ts'))[:10]}"
              f" → {row.get('path')}")
    for plan, _ in todo:
        params = engine.workflow_params(plan.workflow)
        estimate = f", est {_dur(plan.expected_s)}" if plan.expected_s else ""
        print(f"  {plan.slug} · {plan.model} · {params['width']}x{params['height']}"
              f" · seed {params['seed']} · {params['steps']} steps{estimate}")
    print()

    if not todo:
        print("nothing to do — every matching frame is already rendered. "
              "Use --force to render them again.")
        if not args.dry_run:
            write_index(proj.path)
        return 0

    clear = run_preflight(coll, proj, args.phase, args.model, args)
    print()
    if args.dry_run:
        print("dry run — nothing submitted."
              + ("" if clear else " A real run would be refused."))
        return 0

    if not clear:
        if not args.no_preflight:
            print("REFUSED — preflight failed. Fix it, or pass --no-preflight "
                  "to override (the override is written to the ledger).")
            return 1
        print("WARNING: preflight failed and was overridden.\n")

    note = {"preflight": "overridden"} if (args.no_preflight and not clear) else {}
    failures = 0

    for index, (plan, _) in enumerate(todo, 1):
        plan.note = note
        head = f"[{index}/{len(todo)}] {plan.slug} · {plan.model}"
        try:
            outcome = engine.submit(plan, proj.path, proj.name, coll.jobs_path,
                                    url=args.comfyui)
        except comfy.ComfyError as exc:
            print(f"{head}  SUBMIT FAILED: {exc}", file=sys.stderr)
            failures += 1
            continue

        print(f"{head}  queued {outcome.prompt_id[:8]}…", flush=True)
        started = time.time()
        last_tick = [0.0]

        def tick(elapsed: float) -> None:
            # A render can run for hours; say something occasionally, but do not
            # tie how often to how often we poll.
            if elapsed - last_tick[0] >= args.heartbeat:
                last_tick[0] = elapsed
                print(f"    …{_dur(elapsed)} elapsed", flush=True)

        try:
            outcome = engine.watch(
                outcome, proj.path, proj.name, coll.jobs_path, manifest_path,
                url=args.comfyui, timeout_s=args.timeout, poll_s=args.poll,
                on_tick=tick if args.heartbeat > 0 else None)
        except KeyboardInterrupt:
            print(f"\n  detached — {outcome.prompt_id[:8]}… is still running and is in "
                  f"{coll.jobs_path.name}. Use --reconcile once it lands.", file=sys.stderr)
            write_index(proj.path)
            return 130

        if outcome.ok:
            names = ", ".join(f.name for f in outcome.files)
            print(f"    complete in {_dur(outcome.duration_s)} → {names}")
            if plan.kind == "image":
                portal = frames.load_portal(proj.path, plan.slug, project_config)
                if portal:
                    outcome = portalrepair.run(
                        outcome, portal, project_config, adapters.get(plan.model),
                        proj.path, proj.name, folk_collection,
                        coll.jobs_path, manifest_path, url=args.comfyui)
                    if outcome.status == "needs-review":
                        print(f"    portal check: needs-review — see {manifest_path.name}")
                        failures += 1
                    else:
                        print(f"    portal check: pass"
                              + ("" if outcome.plan is plan else " (after repair)"))
        elif outcome.status == "failed":
            print(f"    FAILED after {_dur(outcome.duration_s)}: {outcome.error}",
                  file=sys.stderr)
            failures += 1
        else:
            print(f"    still running after {_dur(time.time() - started)} — "
                  f"recorded in {coll.jobs_path.name}; re-check with "
                  f"./render.py {args.target} --reconcile")

    active = [j for j in jobs.read(coll.jobs_path) if j.active]
    print(f"\n{len(todo) - failures}/{len(todo)} succeeded"
          + (f", {len(skipped)} skipped as already done" if skipped else "")
          + (f"; {len(active)} job(s) still active in the ledger" if active else ""))
    write_index(proj.path)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
