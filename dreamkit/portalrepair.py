"""Portal frames: verify a completed base render, repair it when it's wrong.

Called by render.py right after a portal frame's base render finishes. Runs
the deterministic palette check (``portalcheck``); on fail, and only when the
adapter has a repair pass wired (``Adapter.supports_portal_repair``), submits
a masked re-sample (``Adapter.build_portal_repair``) and re-checks, capped at
``MAX_REPAIRS`` attempts. Past the cap the frame is left ``needs-review``
rather than looped on indefinitely -- a portal that doesn't resolve in two
tries is telling the operator something a third automatic try won't fix. See
docs/design/portal-frames.md.

Every pass, base or repair, already lands in ``renders/manifest.jsonl``
through the normal ``render.py``/``dreamkit/render.py`` path -- this module
appends one more row per check, correlated by ``repairs: <base prompt_sha>``,
rather than editing the row a render pass already wrote: manifest rows are an
append-only ledger the same way a journal segment is, and rewriting one after
the fact is the mistake that invariant exists to rule out.

Cast resolution (folk) is only ever paid for a frame whose check actually
failed -- ``frames.load_portal`` (the cheap check-time lookup) never touches
folk; ``frames.load_scenes`` (full cast, needed only to build a repair
prompt) is called lazily, once, inside the repair branch.
"""

from __future__ import annotations

from pathlib import Path

from . import adapters, comfy, frames, jobs, portalcheck
from . import render as engine

MAX_REPAIRS = 2
SOURCE = "render.py:portal-repair"


def _log(manifest_path: Path, *, slug: str, phase: str, model: str,
         path: str, prompt_id: str, result: portalcheck.Result,
         repairs: str | None, status: str = "checked", note: str = "") -> None:
    row = {
        "slug": slug,
        "phase": phase,
        "engine": "comfyui",
        "model": model,
        "kind": "portal_check",
        "path": path,
        "prompt_id": prompt_id,
        "portal_check": "pass" if result.passed else "fail",
        "regions": [
            {"name": r.name, "dominant_hex": portalcheck.rgb_to_hex(r.dominant),
             "nearest": r.nearest, "expected": r.expected, "passed": r.passed}
            for r in result.regions
        ],
        "status": status,
        "source": SOURCE,
    }
    if repairs:
        row["repairs"] = repairs
    if note:
        row["note"] = note
    jobs.append(manifest_path, row)


def _submit_repair(base_image: str, base_params: dict, base_sha: str, phase: str,
                    scene: frames.Scene, config: dict, adapter: adapters.Adapter,
                    project: Path, project_name: str, jobs_path: Path, manifest_path: Path,
                    url: str, attempt: int) -> "engine.Outcome":
    """Always inpaints the *original* base render, never a previous repair's
    output: ``denoise 1.0`` fully re-noises the masked region regardless of
    what is underneath, so chaining would only lose the width/height/seed/steps
    that a repair's own graph (no ``EmptyLatentImage``) cannot report back --
    with no benefit, since the pixels it would chain from never survive
    anyway. Matches the hand-run experiment too: both tries in the doc reused
    the same attempt-2 render, not each other's output.
    """
    text = frames.build_portal_repair_text(config, scene, model=adapter.name)
    spec = adapters.Spec(
        slug=scene.slug,
        text=text,
        width=int(base_params["width"]),
        height=int(base_params["height"]),
        seed=int(base_params["seed"]) + attempt,
        steps=int(base_params["steps"]),
        portal_image=base_image,
        portal_mask=tuple(scene.portal["mask"]),
    )
    workflow = adapter.build_portal_repair(spec)
    plan = engine.Plan(
        slug=scene.slug,
        model=adapter.name,
        kind="image",
        phase=phase,
        workflow=workflow,
        variant=f"portal-repair-{attempt}",
        manifest_extra={"repairs": base_sha},
    )
    submitted = engine.submit(plan, project, project_name, jobs_path, url=url)
    return engine.watch(submitted, project, project_name, jobs_path, manifest_path,
                        url=url, source=SOURCE)


def run(outcome: "engine.Outcome", portal: dict, config: dict, adapter: adapters.Adapter,
        project: Path, project_name: str, folk_collection: str, jobs_path: Path,
        manifest_path: Path, url: str = comfy.DEFAULT_URL,
        max_repairs: int = MAX_REPAIRS) -> "engine.Outcome":
    """Check *outcome*'s base render against *portal*; repair if it fails.

    No-op for a non-portal frame, a failed/fileless base render -- there is
    nothing to check yet. Returns the final outcome: the base outcome
    unchanged if the check passes, or the last repair attempt (its own
    ``status`` set to ``"needs-review"`` if the cap is hit without a pass).
    """
    if not portal or not outcome.ok or not outcome.files:
        return outcome

    palette = frames.load_palette(config)
    base_plan = outcome.plan
    result = portalcheck.check(outcome.files[0], portal, palette)
    _log(manifest_path, slug=base_plan.slug, phase=base_plan.phase, model=base_plan.model,
         path=str(outcome.files[0].relative_to(project)), prompt_id=outcome.prompt_id,
         result=result, repairs=None)
    if result.passed:
        return outcome

    if not adapter.supports_portal_repair:
        _log(manifest_path, slug=base_plan.slug, phase=base_plan.phase, model=base_plan.model,
             path=str(outcome.files[0].relative_to(project)), prompt_id=outcome.prompt_id,
             result=result, repairs=None, status="needs-review",
             note=f"{adapter.name} has no portal-repair pass wired")
        outcome.status = "needs-review"
        return outcome

    scenes = frames.load_scenes(project, slug_filter=base_plan.slug, config=config,
                                folk_collection=folk_collection)
    scene = scenes[0]
    base_sha = base_plan.prompt_sha
    base_image = str(outcome.files[0].relative_to(project))
    base_params = engine.workflow_params(base_plan.workflow)
    current = outcome

    for attempt in range(1, max_repairs + 1):
        current = _submit_repair(base_image, base_params, base_sha, base_plan.phase,
                                 scene, config, adapter, project, project_name,
                                 jobs_path, manifest_path, url, attempt)
        if not current.ok or not current.files:
            return current  # the repair pass itself failed -- surfaced as-is, not looped

        result = portalcheck.check(current.files[0], portal, palette)
        _log(manifest_path, slug=scene.slug, phase=current.plan.phase, model=adapter.name,
             path=str(current.files[0].relative_to(project)), prompt_id=current.prompt_id,
             result=result, repairs=base_sha)
        if result.passed:
            return current

    _log(manifest_path, slug=scene.slug, phase=current.plan.phase, model=adapter.name,
         path=str(current.files[0].relative_to(project)), prompt_id=current.prompt_id,
         result=result, repairs=base_sha, status="needs-review",
         note=f"still failing after {max_repairs} repair(s)")
    current.status = "needs-review"
    return current
