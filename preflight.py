#!/usr/bin/env python3
"""Decide whether a long render may start. Exits non-zero when it may not.

A long H3 render costs hours and has taken this machine down. Every check here
exists because something went wrong without it:

    ./preflight.py already-floating --phase final --model minimax_h3

Checks, in order of what they protect:

  gate          a human approved this exact text for this phase, and the
                approval reached the remote
  delegation    no referenced folk entity forbids depiction (depict: none),
                and an agent-written gate (delegated: true) is allowed by
                the project's delegation as capped by folk
  working tree  no uncommitted creative edits -- otherwise you render something
                that is not what was approved
  comfyui       reachable and new enough for the model
  queue         idle, so the run is not competing for the same memory
  memory        enough free for the model's weights plus working headroom
  model files   present, and at full size rather than half-downloaded
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dreamkit import collections as coll_mod  # noqa: E402
from dreamkit import config  # noqa: E402
from dreamkit import comfy, delegation, project, yamlio  # noqa: E402

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"


@dataclass
class Check:
    state: str
    name: str
    detail: str


def _version_tuple(v: str) -> tuple:
    out = []
    for part in v.split("."):
        digits = "".join(c for c in part if c.isdigit())
        out.append(int(digits) if digits else 0)
    return tuple(out)


def load_profiles(path: Path) -> dict:
    if not path.exists():
        return {}
    return (yamlio.load(path) or {}).get("profiles") or {}


def check_delegation(coll, proj: project.Project, resolver=None) -> Check:
    """Per-project delegation capped by folk (docs/design/per-project-delegation.md).

    FAIL when a referenced entity is `depict: none` in folk: it must not be
    rendered even with a human's approval. FAIL when the gate was written by
    an agent (`delegated: true`) but the effective delegation is not
    `gate: self`. WARN when a folk ref could not be read (it counts as
    human) or the project uses a deprecated form.
    """
    kwargs = {"resolver": resolver} if resolver else {}
    d = delegation.resolve(proj.path, proj.collection, proj.delegation_raw,
                           coll.policy, **kwargs)
    if d.forbidden:
        return Check(FAIL, "delegation",
                     "folk forbids depicting " + ", ".join(d.forbidden)
                     + " (depict: none) — not even with a human's approval")
    if proj.gate.delegated and d.gate != delegation.SELF:
        why = ", ".join(d.limits) if d.limits else "this project's delegation.gate is human"
        return Check(FAIL, "delegation",
                     f"the gate was written by an agent (delegated: true) but only a human may approve here: {why}")
    if d.errors or d.notes:
        return Check(WARN, "delegation", "; ".join(d.errors + d.notes) + f" — {d.describe()}")
    return Check(PASS, "delegation", d.describe())


def check_gate(proj: project.Project, phase: str) -> Check:
    g = proj.gate
    if g.allows(phase):
        who = g.approved_by or "unknown"
        return Check(PASS, "gate", f"cleared for {phase} by {who} at {g.approved_commit[:8]}")
    if g.state == project.GATE_NONE:
        return Check(FAIL, "gate", f"not gated — nothing approves {phase}")
    if g.state == project.GATE_STALE:
        n = len(g.changed_paths)
        first = ", ".join(g.changed_paths[:3])
        return Check(FAIL, "gate", f"STALE — {n} gated file(s) changed since approval: {first}")
    if g.state == project.GATE_UNPUSHED:
        return Check(FAIL, "gate", "approved commit is not on the remote — push first")
    if g.state == project.GATE_BAD_COMMIT:
        return Check(FAIL, "gate", "approved commit does not exist in this repo")
    if g.state == project.GATE_OK:
        return Check(FAIL, "gate", f"cleared for {g.cleared_for!r}, not {phase!r}")
    return Check(FAIL, "gate", g.state)


def check_tree(c) -> Check:
    g = c.git
    if not g.is_repo:
        return Check(FAIL, "working tree", "not a git repo")
    problems = []
    if g.dirty_human:
        problems.append(f"{len(g.dirty_human)} uncommitted text file(s)")
    if g.ahead:
        problems.append(f"{g.ahead} unpushed commit(s)")
    if problems:
        return Check(FAIL, "working tree", "; ".join(problems))
    detail = "clean and pushed"
    if g.dirty_machine:
        detail += f" ({len(g.dirty_machine)} metadata file(s) pending sync)"
    return Check(WARN if g.dirty_machine else PASS, "working tree", detail)


def fetch_stats(url: str) -> dict | None:
    try:
        with urllib.request.urlopen(f"{url}/system_stats", timeout=10) as resp:
            return json.load(resp)
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return None


def check_comfyui(stats: dict | None, profile: dict) -> Check:
    if stats is None:
        return Check(FAIL, "comfyui", "unreachable")
    version = stats.get("system", {}).get("comfyui_version", "?")
    need = profile.get("min_comfyui")
    if need and _version_tuple(version) < _version_tuple(need):
        return Check(FAIL, "comfyui", f"{version} — needs {need}+")
    return Check(PASS, "comfyui", f"{version}" + (f" (needs {need}+)" if need else ""))


def check_queue(snap: comfy.QueueSnapshot) -> Check:
    if not snap.reachable:
        return Check(FAIL, "queue", "unreachable")
    if snap.running:
        return Check(FAIL, "queue", f"{len(snap.running)} job(s) already running")
    if snap.pending:
        return Check(WARN, "queue", f"{len(snap.pending)} job(s) pending ahead of this one")
    return Check(PASS, "queue", "idle")


def check_memory(stats: dict | None, profile: dict) -> Check:
    if stats is None:
        return Check(FAIL, "memory", "unreachable")
    need = profile.get("requires_gb")
    system = stats.get("system", {})
    free_gb = system.get("ram_free", 0) / 1e9
    total_gb = system.get("ram_total", 0) / 1e9
    if not need:
        return Check(WARN, "memory", f"{free_gb:.1f} GB free — no requirement declared for this model")
    if free_gb < need:
        return Check(FAIL, "memory",
                     f"{free_gb:.1f} GB free of {total_gb:.1f} — needs ~{need} GB")
    margin = free_gb - need
    if margin < 10:
        return Check(WARN, "memory",
                     f"{free_gb:.1f} GB free — needs ~{need} GB, only {margin:.1f} GB spare")
    return Check(PASS, "memory", f"{free_gb:.1f} GB free — needs ~{need} GB")


def check_model_files(profile: dict, url: str, ssh_host: str | None, models_dir: str) -> Check:
    files = profile.get("files") or []
    if not files:
        return Check(WARN, "model files", "no files declared for this model")

    names = {Path(f["path"]).name: f for f in files}

    # Presence: scan /object_info for the filenames ComfyUI can actually see.
    seen: set[str] = set()
    try:
        with urllib.request.urlopen(f"{url}/object_info", timeout=60) as resp:
            info = json.load(resp)
        for node in info.values():
            required = node.get("input", {}).get("required", {})
            optional = node.get("input", {}).get("optional", {})
            for spec in list(required.values()) + list(optional.values()):
                if isinstance(spec, list) and spec and isinstance(spec[0], list):
                    for option in spec[0]:
                        if isinstance(option, str):
                            seen.add(Path(option).name)
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return Check(WARN, "model files", "could not read /object_info")

    absent = sorted(n for n in names if n not in seen)
    if absent:
        return Check(FAIL, "model files", f"not visible to ComfyUI: {', '.join(absent)}")

    if not ssh_host or not models_dir:
        return Check(WARN, "model files",
                     f"{len(names)}/{len(names)} visible — size unverified "
                     "(a partial download still appears in /object_info)")

    # Size: /object_info lists partial downloads, so verify bytes on disk.
    import subprocess
    paths = " ".join(f"{models_dir}/{f['path']}" for f in files)
    try:
        out = subprocess.run(
            ["ssh", ssh_host, f"stat -c '%n %s' {paths} 2>/dev/null"],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return Check(WARN, "model files", f"{len(names)} visible — size check failed to run")

    sizes = {}
    for line in out.stdout.splitlines():
        parts = line.rsplit(" ", 1)
        if len(parts) == 2 and parts[1].isdigit():
            sizes[Path(parts[0]).name] = int(parts[1])

    short = []
    for name, spec in names.items():
        actual = sizes.get(name)
        expected = float(spec.get("gb", 0)) * 1e9
        if actual is None:
            short.append(f"{name} (not on disk)")
        elif expected and actual < expected * 0.97:
            short.append(f"{name} ({actual/1e9:.1f} of {expected/1e9:.1f} GB)")
    if short:
        return Check(FAIL, "model files", "incomplete: " + "; ".join(short))
    return Check(PASS, "model files", f"{len(names)}/{len(names)} present at full size")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="project name, or collection/project")
    ap.add_argument("--phase", required=True, choices=project.PHASES,
                    help="the phase this run belongs to; the gate must clear it")
    ap.add_argument("--model", help="key in model_profiles.yaml")
    ap.add_argument("--root")
    ap.add_argument("--collection", action="append", default=[])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--comfyui", default=comfy.DEFAULT_URL)
    ap.add_argument("--ssh-host", default=config.get("ssh_host"),
                    help="host to size-check model files on; empty to skip")
    ap.add_argument("--models-dir", default=config.get("models_dir"))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    coll_name, _, proj_name = args.target.rpartition("/")
    include = list(args.collection) + ([coll_name] if coll_name else [])
    root = coll_mod.workspace_root(args.root)
    colls = coll_mod.discover(root, include=include, all_visible=args.all)

    found = [(c, p) for c in colls for p in c.projects
             if p.name == proj_name and (not coll_name or c.name == coll_name)]
    if not found:
        print(f"project not found: {args.target}", file=sys.stderr)
        print("(a private collection needs --collection <name>, and must be cloned here)",
              file=sys.stderr)
        return 2
    if len(found) > 1:
        names = ", ".join(f"{c.name}/{p.name}" for c, p in found)
        print(f"ambiguous: {names} — qualify with collection/project", file=sys.stderr)
        return 2

    c, proj = found[0]
    profiles = load_profiles(Path(__file__).resolve().parent / "model_profiles.yaml")
    profile = profiles.get(args.model or "", {})
    if args.model and not profile:
        print(f"unknown model {args.model!r}; known: {', '.join(sorted(profiles))}", file=sys.stderr)
        return 2

    stats = fetch_stats(args.comfyui)
    snap = comfy.snapshot(args.comfyui)

    checks = [
        check_gate(proj, args.phase),
        check_delegation(c, proj),
        check_tree(c),
        check_comfyui(stats, profile),
        check_queue(snap),
        check_memory(stats, profile),
    ]
    if profile:
        checks.append(check_model_files(profile, args.comfyui,
                                        args.ssh_host or None, args.models_dir))

    failed = [c_ for c_ in checks if c_.state == FAIL]
    warned = [c_ for c_ in checks if c_.state == WARN]

    if args.json:
        print(json.dumps({
            "target": f"{c.name}/{proj.name}",
            "phase": args.phase,
            "model": args.model,
            "ok": not failed,
            "checks": [{"state": k.state, "name": k.name, "detail": k.detail} for k in checks],
        }, indent=2))
        return 1 if failed else 0

    label = profile.get("label", args.model) if profile else "no model specified"
    print(f"preflight: {c.name}/{proj.name} → {args.phase} ({label})\n")
    width = max(len(k.name) for k in checks)
    for k in checks:
        print(f"  {k.state:4}  {k.name.ljust(width)}  {k.detail}")
    print()

    if failed:
        print(f"REFUSED — {len(failed)} check(s) failed.")
        return 1
    if warned:
        print(f"OK with {len(warned)} warning(s).")
        est = (profile.get("typical_runtime_s") or {})
        if est:
            pretty = ", ".join(f"{k} ≈ {v/60:.0f} min" for k, v in est.items())
            print(f"Measured runtimes: {pretty}")
        return 0
    print("OK — clear to launch.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
