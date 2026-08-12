"""The shared render loop: submit, watch, and leave a trace either way.

The rule this module exists to enforce: **the ledger record is written before
the render can go wrong.** A ``queued`` row lands in ``jobs.jsonl`` the moment
ComfyUI returns a prompt_id, not when the render finishes. On 2026-08-08 an H3
render OOM-killed the render host 49 minutes in and left no record at all -- the job was
only ever in the poller's memory. With the row already on disk, that same crash
now leaves a ``running`` job a later session can see and reconcile.

Consequences of ordering it that way, which are features rather than costs:

* a watcher that is killed leaves the job ``running``, and ``status.py``
  cross-checks it against the live queue;
* a poll timeout is **not** a failure -- the render is still going, and the
  ledger keeps saying so;
* ``reconcile`` closes out jobs whose watcher never came back, downloading the
  outputs the crashed run never collected.

Two ledgers, two meanings: ``jobs.jsonl`` is per collection and tracks *work*;
``renders/manifest.jsonl`` is per project and tracks *artifacts*.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import adapters, comfy, jobs

SOURCE = "render.py"

# How often to ask; H3 runs for hours, so a fast poll buys nothing.
POLL_SECONDS = 10


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def blob_sha(data: bytes) -> str:
    """Git's blob hash for *data* -- the same value ``git hash-object`` prints.

    Used as ``prompt_sha``: it identifies the exact compiled bytes that were
    submitted, and unlike a commit id it exists before the prompt is committed.
    """
    header = f"blob {len(data)}\0".encode()
    return hashlib.sha1(header + data).hexdigest()


@dataclass
class Plan:
    """One frame, one model, ready to submit."""

    slug: str
    model: str                       # canonical adapter name
    kind: str                        # image | video
    phase: str
    workflow: dict
    prompt_path: Path | None = None  # the compiled file, when it came from one
    expected_s: int | None = None
    variant: str | None = None
    description: str | None = None
    # Merged into the ``queued`` ledger row. Used to record how a render was
    # launched when that is itself worth knowing -- an overridden preflight, say.
    note: dict = field(default_factory=dict)
    # Merged into the manifest row on completion or failure -- a portal repair
    # pass uses this for ``repairs: <prompt_sha of the row it corrects>``
    # (portal-frames.md). Generic on purpose: this module knows nothing about
    # portals, only that some plans want extra fields on their own row.
    manifest_extra: dict = field(default_factory=dict)
    _prompt_sha: str | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        # Frozen now, not read lazily: a compiled prompt file can be edited on
        # disk while this plan's render is still in flight on the GPU, and the
        # ledger must record the bytes that were actually submitted, not
        # whatever happens to be on disk when something later asks. Plans built
        # without a prompt_path (``reconcile``, which fills in ``workflow``
        # after construction from what the server actually ran) fall through to
        # the lazy path below, since there the later value is the correct one.
        if self.prompt_path and self.prompt_path.exists():
            self._prompt_sha = blob_sha(self.prompt_path.read_bytes())

    @property
    def prompt_sha(self) -> str:
        if self._prompt_sha is not None:
            return self._prompt_sha
        return blob_sha(json.dumps(self.workflow, indent=2).encode())


@dataclass
class Outcome:
    plan: Plan
    prompt_id: str = ""
    status: str = ""                 # queued | running | complete | failed | detached
    error: str = ""
    files: list[Path] = field(default_factory=list)
    duration_s: float | None = None

    @property
    def ok(self) -> bool:
        return self.status == "complete"


# --------------------------------------------------------------------------
# Reading facts back out of the workflow
# --------------------------------------------------------------------------

def _find_input(workflow: dict, classes: tuple[str, ...], key: str):
    for node in workflow.values():
        if node.get("class_type") in classes and key in (node.get("inputs") or {}):
            value = node["inputs"][key]
            if not isinstance(value, list):   # a list is a wire, not a literal
                return value
    return None


def workflow_params(workflow: dict) -> dict:
    """Seed, steps and dimensions as actually submitted.

    Read back out of the graph rather than carried alongside it, so the manifest
    describes the bytes that were sent even when a prompt file was hand-edited.
    """
    seed = _find_input(workflow, ("KSampler", "KSamplerAdvanced"), "seed")
    if seed is None:
        seed = _find_input(workflow, ("RandomNoise",), "noise_seed")
    steps = _find_input(workflow, ("KSampler", "KSamplerAdvanced", "BasicScheduler",
                                   "LTXVScheduler"), "steps")
    width = _find_input(workflow, ("EmptyLatentImage", "Wan22ImageToVideoLatent",
                                   "WanImageToVideo", "MiniMaxH3ImageToVideo",
                                   "EmptyLTXVLatentVideo"), "width")
    height = _find_input(workflow, ("EmptyLatentImage", "Wan22ImageToVideoLatent",
                                    "WanImageToVideo", "MiniMaxH3ImageToVideo",
                                    "EmptyLTXVLatentVideo"), "height")
    length = _find_input(workflow, ("Wan22ImageToVideoLatent", "WanImageToVideo",
                                    "MiniMaxH3ImageToVideo", "EmptyLTXVLatentVideo"), "length")
    return {"seed": seed, "steps": steps, "width": width, "height": height, "length": length}


def content_sha(path: Path) -> str:
    """sha256 of the rendered bytes.

    Recorded per artifact so a duplicate is visible without leaving the
    manifest. Two rows with one ``content_sha`` and two ``prompt_id``s is the
    exact signature of a resumed-from-scratch run against a pinned seed -- the
    thing this file's `satisfied` check exists to prevent. Cheap to compute
    next to a render that took 80 seconds.
    """
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _kind_of(path: Path, default: str) -> str:
    suffix = path.suffix.lower()
    if suffix in (".png", ".jpg", ".jpeg", ".webp"):
        return "image"
    if suffix in (".mp4", ".webm", ".mkv", ".mov", ".gif"):
        return "video"
    if suffix in (".wav", ".flac", ".mp3", ".ogg"):
        return "audio"
    return default


def _duration(job: dict, started: float | None) -> float | None:
    """Server-reported execution time when available, wall clock otherwise."""
    stamps = {}
    for message in (job.get("status") or {}).get("messages") or []:
        if isinstance(message, list) and len(message) == 2 and isinstance(message[1], dict):
            ts = message[1].get("timestamp")
            if isinstance(ts, (int, float)):
                stamps[message[0]] = ts / 1000.0
    start = stamps.get("execution_start")
    end = stamps.get("execution_success") or stamps.get("execution_error")
    if start and end and end >= start:
        return round(end - start, 1)
    return round(time.time() - started, 1) if started else None


# --------------------------------------------------------------------------
# What has already been rendered
# --------------------------------------------------------------------------

def plan_key(plan: "Plan") -> tuple[str, str, str, str, str]:
    """What makes two renders the same render.

    ``prompt_sha`` is the load-bearing element: it is the exact bytes that get
    submitted, so an edit to the frame, the cast, the look -- anything that
    reaches the compiled prompt -- changes the key and the frame renders again.
    Phase and variant are separate because a test render does not satisfy a
    final one, and a variant is asked for on purpose.
    """
    return (plan.slug, plan.model, plan.phase, plan.variant or "", plan.prompt_sha)


def _row_key(row: dict) -> tuple[str, str, str, str, str]:
    return (str(row.get("slug") or ""), str(row.get("model") or ""),
            str(row.get("phase") or ""), str(row.get("variant") or ""),
            str(row.get("prompt_sha") or ""))


def satisfied(manifest_path: Path, project: Path) -> dict[tuple, dict]:
    """Completed renders whose file is **still on disk**, keyed by `plan_key`.

    A manifest row is a claim, not proof. ``renders/`` is gitignored cache, so a
    row committed from one machine says nothing about this one --
    ``already-floating`` logs 101 render rows and has one actual PNG. Treating a
    row as done would then skip a frame that does not exist here, which is a
    worse failure than redoing it. So the file is stat'd, and only a row backed
    by bytes counts.

    Later rows win, so a re-render recorded after a delete is what is returned.
    """
    found: dict[tuple, dict] = {}
    for row in jobs.read_records(manifest_path):
        if row.get("status") != "complete":
            continue
        rel = row.get("path")
        if not rel or not (project / str(rel)).is_file():
            continue
        found[_row_key(row)] = row
    return found


# --------------------------------------------------------------------------
# Preparing a workflow for submission
# --------------------------------------------------------------------------

def prepare(workflow: dict, project: Path, url: str) -> tuple[dict, list[str]]:
    """Upload any ``LoadImage`` reference that names a file inside the project.

    Compiled prompts reference keyframes by project-relative path, because that
    is what is reproducible and reviewable in git. ComfyUI only accepts names it
    has been given, so the upload happens here, on a copy -- the prompt file on
    disk keeps the readable path.
    """
    prepared = json.loads(json.dumps(workflow))
    uploaded: list[str] = []
    for node in prepared.values():
        if node.get("class_type") != "LoadImage":
            continue
        reference = (node.get("inputs") or {}).get("image")
        if not isinstance(reference, str) or not reference:
            continue
        local = (project / reference).resolve()
        if not local.is_file():
            continue  # already a name ComfyUI knows, or genuinely missing
        node["inputs"]["image"] = comfy.upload_image(local, url=url)
        uploaded.append(reference)
    return prepared, uploaded


# --------------------------------------------------------------------------
# The loop
# --------------------------------------------------------------------------

def _job_record(plan: Plan, project_name: str, prompt_id: str, **extra) -> dict:
    record = {
        "prompt_id": prompt_id,
        "project": project_name,
        "slug": plan.slug,
        "phase": plan.phase,
        "model": plan.model,
    }
    record.update(extra)
    return record


def _manifest_record(plan: Plan, prompt_id: str, params: dict, **extra) -> dict:
    record = {
        "ts": _now(),
        "slug": plan.slug,
        "phase": plan.phase,
        "engine": "comfyui",
        "model": plan.model,
        "kind": plan.kind,
        "variant": plan.variant,
        "description": plan.description,
        "prompt_sha": plan.prompt_sha,
        "prompt_id": prompt_id,
        "rating": None,
        "source": SOURCE,
        **params,
    }
    record.update(extra)
    record.update(plan.manifest_extra)
    return record


def submit(plan: Plan, project: Path, project_name: str, jobs_path: Path,
           url: str = comfy.DEFAULT_URL) -> Outcome:
    """Upload inputs, queue the workflow, and record it before anything else.

    The ``queued`` append is the whole point of this function's ordering: after
    it returns, the job exists on disk whatever happens to this process.
    """
    prepared, _ = prepare(plan.workflow, project, url)
    prompt_id = comfy.submit(prepared, url=url)

    jobs.append(jobs_path, _job_record(
        plan, project_name, prompt_id,
        status="queued",
        submitted=_now(),
        expected_s=plan.expected_s,
        prompt_sha=plan.prompt_sha,
        finished=None,
        error=None,
        **plan.note,
    ))
    return Outcome(plan=plan, prompt_id=prompt_id, status="queued")


def watch(outcome: Outcome, project: Path, project_name: str, jobs_path: Path,
          manifest_path: Path, url: str = comfy.DEFAULT_URL,
          timeout_s: float | None = None, poll_s: float = POLL_SECONDS,
          on_tick=None, source: str = SOURCE) -> Outcome:
    """Poll one submitted job to a terminal state, writing both ledgers.

    Returns with ``status="running"`` on timeout or interruption -- neither is a
    failure, and the ledger keeps saying the job is alive so a later session or
    ``reconcile`` can pick it up. ``source`` is recorded on the manifest row --
    a portal repair pass (portalrepair.py) passes its own so the row is
    distinguishable from a normal base render, same posture as ``reconcile``'s.
    """
    plan = outcome.plan
    started = time.time()
    marked_running = False
    deadline = started + timeout_s if timeout_s else None

    try:
        while True:
            job = comfy.history(outcome.prompt_id, url=url)
            if job is not None:
                return _finish(outcome, job, started, project, project_name,
                               jobs_path, manifest_path, url, source=source)

            if not marked_running:
                snapshot = comfy.snapshot(url)
                if outcome.prompt_id in snapshot.running:
                    jobs.append(jobs_path, _job_record(
                        plan, project_name, outcome.prompt_id, status="running"))
                    outcome.status = "running"
                    marked_running = True

            if deadline and time.time() > deadline:
                jobs.append(jobs_path, _job_record(
                    plan, project_name, outcome.prompt_id,
                    status="running",
                    note=f"watcher stopped waiting after {int(time.time() - started)}s; "
                         "job may still be running",
                ))
                outcome.status = "running"
                return outcome

            if on_tick:
                on_tick(time.time() - started)
            time.sleep(poll_s)

    except KeyboardInterrupt:
        # Detaching is not cancelling. Leave the job active and say so, so the
        # next session finds it instead of assuming it never happened.
        jobs.append(jobs_path, _job_record(
            plan, project_name, outcome.prompt_id,
            status="running", note="watcher detached (interrupted)"))
        outcome.status = "running"
        raise


def _finish(outcome: Outcome, job: dict, started: float | None, project: Path,
            project_name: str, jobs_path: Path, manifest_path: Path,
            url: str, source: str = SOURCE) -> Outcome:
    """Record a job that has left the queue: failure, or files on disk."""
    plan = outcome.plan
    params = workflow_params(plan.workflow)
    duration = _duration(job, started)
    error = comfy.job_failed(job)

    if error:
        jobs.append(jobs_path, _job_record(
            plan, project_name, outcome.prompt_id,
            status="failed", finished=_now(), error=error, duration_s=duration))
        jobs.append(manifest_path, _manifest_record(
            plan, outcome.prompt_id, params,
            status="failed", path=None, bytes=None, duration_s=duration,
            error=error, source=source))
        outcome.status, outcome.error, outcome.duration_s = "failed", error, duration
        return outcome

    dest = project / "renders" / plan.slug
    for item in comfy.outputs(job):
        path = comfy.fetch(item, dest, url=url)
        outcome.files.append(path)
        jobs.append(manifest_path, _manifest_record(
            plan, outcome.prompt_id, params,
            status="complete",
            kind=_kind_of(path, plan.kind),
            path=str(path.relative_to(project)),
            bytes=path.stat().st_size,
            content_sha=content_sha(path),
            duration_s=duration,
            source=source,
        ))

    if not outcome.files:
        # ComfyUI reports success but saved nothing -- a known first-load quirk.
        # Recording it as complete would put a phantom render in the manifest.
        note = "job succeeded but produced no output file"
        jobs.append(jobs_path, _job_record(
            plan, project_name, outcome.prompt_id,
            status="failed", finished=_now(), error=note, duration_s=duration))
        outcome.status, outcome.error, outcome.duration_s = "failed", note, duration
        return outcome

    jobs.append(jobs_path, _job_record(
        plan, project_name, outcome.prompt_id,
        status="complete", finished=_now(), error=None, duration_s=duration,
        files=len(outcome.files)))
    outcome.status, outcome.duration_s = "complete", duration
    return outcome


def render(plan: Plan, project: Path, project_name: str, jobs_path: Path,
           manifest_path: Path, url: str = comfy.DEFAULT_URL,
           timeout_s: float | None = None, poll_s: float = POLL_SECONDS,
           on_tick=None, source: str = SOURCE) -> Outcome:
    """Submit and watch. Convenience wrapper over the two halves."""
    outcome = submit(plan, project, project_name, jobs_path, url=url)
    return watch(outcome, project, project_name, jobs_path, manifest_path,
                 url=url, timeout_s=timeout_s, poll_s=poll_s, on_tick=on_tick,
                 source=source)


# --------------------------------------------------------------------------
# Recovery
# --------------------------------------------------------------------------

def reconcile(collection, projects: dict[str, Path],
              url: str = comfy.DEFAULT_URL) -> list[Outcome]:
    """Close out ledger jobs whose watcher never came back.

    For each job still marked active: if the server has it in history, finish it
    properly -- including downloading outputs the crashed run never collected.
    If the server has never heard of it and it is not queued, it died with the
    process (or the container restarted), and it is recorded as such.
    """
    snapshot = comfy.snapshot(url)
    if not snapshot.reachable:
        raise comfy.ComfyError(f"ComfyUI unreachable: {snapshot.error}")

    settled: list[Outcome] = []
    for job in jobs.read(collection.jobs_path):
        if not job.active:
            continue
        project = projects.get(job.project)
        if project is None:
            continue

        try:
            kind = adapters.get(job.model).kind
        except KeyError:
            kind = "other"   # a model that has since been renamed or removed
        plan = Plan(slug=job.slug, model=job.model, kind=kind, phase=job.phase, workflow={})
        outcome = Outcome(plan=plan, prompt_id=job.prompt_id, status=job.status)

        record = comfy.history(job.prompt_id, url=url)
        if record is not None:
            # The workflow the server actually ran beats anything we could
            # reconstruct, so read the params straight back out of it.
            plan.workflow = record.get("prompt", [None, None, {}])[2] \
                if isinstance(record.get("prompt"), list) and len(record["prompt"]) > 2 else {}
            settled.append(_finish(
                outcome, record, None, project, job.project,
                collection.jobs_path, project / "renders" / "manifest.jsonl",
                url, source="reconcile"))
            continue

        if job.prompt_id in snapshot.running or job.prompt_id in snapshot.pending:
            continue  # genuinely still going; leave it alone

        jobs.append(collection.jobs_path, {
            "prompt_id": job.prompt_id,
            "project": job.project,
            "slug": job.slug,
            "phase": job.phase,
            "model": job.model,
            "status": "cancelled",
            "finished": _now(),
            "error": "not in queue and not in history — lost to a restart or crash",
        })
        outcome.status = "cancelled"
        settled.append(outcome)

    return settled
