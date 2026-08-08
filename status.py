#!/usr/bin/env python3
"""What is in the workspace, and what is safe to spend GPU hours on.

Run this first in any session. Everything it prints is derived from disk and
git -- it never writes.

    ./status.py                       # open collections only
    ./status.py --collection private  # opt in explicitly
    ./status.py --all                 # every collection cloned here
    ./status.py --ready final         # projects gated for a full render
    ./status.py --json                # machine-readable
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dreamkit import collections as coll_mod  # noqa: E402
from dreamkit import comfy, delegation, jobs, project  # noqa: E402


def _age(iso: str) -> str:
    if not iso:
        return "never"
    try:
        then = datetime.fromisoformat(iso)
    except ValueError:
        return "?"
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    secs = (datetime.now(timezone.utc) - then).total_seconds()
    if secs < 0:
        return "just now"
    for limit, div, unit in ((3600, 60, "m"), (86400, 3600, "h"), (float("inf"), 86400, "d")):
        if secs < limit:
            return f"{int(secs // div)}{unit} ago"
    return "?"


def _dur(secs: float | None) -> str:
    if secs is None:
        return "?"
    secs = int(secs)
    return f"{secs // 3600}h{(secs % 3600) // 60:02d}m" if secs >= 3600 else f"{secs // 60}m"


def _sync_line(c) -> str:
    g = c.git
    if not g.is_repo:
        return "not a git repo"
    bits = []
    if not g.upstream:
        bits.append("NO REMOTE")
    else:
        bits.append(f"synced {_age(g.last_commit_iso)}" if g.synced else "OUT OF SYNC")
    if g.ahead:
        bits.append(f"{g.ahead} unpushed")
    if g.behind:
        bits.append(f"{g.behind} behind")
    if g.dirty_machine:
        bits.append(f"{len(g.dirty_machine)} uncommitted metadata")
    if g.dirty_human:
        bits.append(f"{len(g.dirty_human)} uncommitted text")
    if not g.dirty_human and not g.dirty_machine:
        bits.append("clean")
    if g.sync_error:
        bits.append(f"SYNC ERROR: {g.sync_error}")
    return "  ·  ".join(bits)


def render_text(colls, snap, ready_for: str | None) -> str:
    out: list[str] = []
    for c in colls:
        out.append(f"collection: {c.name}  ·  {_sync_line(c)}")
        for err in c.errors:
            out.append(f"  ! {err}")

        by_pid = {j.prompt_id: j for j in jobs.read(c.jobs_path)}
        active_by_project: dict[str, list] = {}
        for j in by_pid.values():
            if j.active:
                active_by_project.setdefault(j.project, []).append(j)

        projects = c.projects
        if ready_for:
            projects = [p for p in projects if p.gate.allows(ready_for)]

        if not projects:
            out.append("  (no projects)" if not ready_for else f"  (none gated for {ready_for})")
            out.append("")
            continue

        rows = [("PROJECT", "PHASE", "GATE", "FRAMES", "RENDERED", "RUNNING")]
        for p in projects:
            running = active_by_project.get(p.name, [])
            if running:
                elapsed = snap.elapsed(running[0].prompt_id) if snap.reachable else None
                label = f"{len(running)} job{'s' if len(running) > 1 else ''}"
                if elapsed is not None:
                    label += f", {_dur(elapsed)}"
                elif not snap.reachable:
                    label += ", ?"
            else:
                label = "—"
            done = len(p.rendered_slugs & set(p.frame_slugs))
            gate_label = p.gate.describe()
            d = _delegation(c, p)
            if d is not None and p.gate.state == project.GATE_NONE:
                gate_label = ("— not gated (self OK)" if d.gate == delegation.SELF
                              else "— not gated (self capped by folk)")
            elif d is not None and p.gate.delegated and d.gate != delegation.SELF:
                gate_label += " — agent gate NOT allowed"
            rows.append((
                p.name,
                p.phase if p.status == "active" else f"{p.phase} ({p.status})",
                gate_label,
                str(len(p.frames)),
                f"{done}/{len(p.frames)}" if p.frames else "—",
                label,
            ))

        widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
        for row in rows:
            out.append("  " + "  ".join(v.ljust(widths[i]) for i, v in enumerate(row)).rstrip())

        for p in projects:
            for err in p.errors:
                out.append(f"  ! {p.name}: {err}")

        actives = [j for j in by_pid.values() if j.active]
        if actives:
            out.append("")
            for j in actives:
                elapsed = snap.elapsed(j.prompt_id) if snap.reachable else None
                state = "running" if elapsed is not None else j.status
                detail = f"elapsed {_dur(elapsed)}" if elapsed is not None else f"since {j.submitted or '?'}"
                est = f", est {_dur(j.expected_s)}" if j.expected_s else ""
                out.append(f"  job {state}: {j.project}/{j.slug} · {j.model} · {detail}{est}")
                if not snap.reachable and not snap.skipped and j.status == "running":
                    out.append("       (not confirmed — ComfyUI unreachable)")

        if c.git.dirty_human:
            out.append("")
            out.append("  uncommitted text: " + ", ".join(c.git.dirty_human[:6])
                       + (" …" if len(c.git.dirty_human) > 6 else ""))
        out.append("")

    if not snap.reachable and not snap.skipped:
        out.append(f"ComfyUI unreachable ({snap.error}) — job state is from the ledger only.")
    return "\n".join(out).rstrip() + "\n"


def _delegation(c, p):
    """Effective delegation, resolved against folk only when the project asks
    for self-approval or carries an agent-written gate. Everything else is
    human by default, so status never pays for folk calls it doesn't need.
    """
    req, _notes = delegation.request(p.delegation_raw, c.policy)
    if req["gate"] != delegation.SELF and not p.gate.delegated:
        return None
    return delegation.resolve(p.path, p.collection, p.delegation_raw, c.policy)


def _delegation_json(c, p) -> dict:
    d = _delegation(c, p)
    if d is not None:
        return d.as_dict()
    return {"request": delegation.request(p.delegation_raw, c.policy)[0]}


def render_json(colls, snap) -> str:
    payload = {
        "comfyui": {"reachable": snap.reachable, "error": snap.error},
        "collections": [
            {
                "name": c.name,
                "visibility": c.visibility,
                "policy": c.policy,
                "git": {
                    "branch": c.git.branch,
                    "upstream": c.git.upstream,
                    "ahead": c.git.ahead,
                    "behind": c.git.behind,
                    "dirty_human": c.git.dirty_human,
                    "dirty_machine": c.git.dirty_machine,
                    "synced": c.git.synced,
                    "sync_error": c.git.sync_error,
                },
                "errors": c.errors,
                "projects": [
                    {
                        "name": p.name,
                        "title": p.title,
                        "phase": p.phase,
                        "status": p.status,
                        "gate": {
                            "state": p.gate.state,
                            "cleared_for": p.gate.cleared_for,
                            "approved_commit": p.gate.approved_commit,
                            "changed_paths": p.gate.changed_paths,
                            "delegated": p.gate.delegated,
                        },
                        "delegation": _delegation_json(c, p),
                        "frames": len(p.frames),
                        "rendered": sorted(p.rendered_slugs),
                        "unrendered": p.unrendered,
                        "errors": p.errors,
                    }
                    for p in c.projects
                ],
                "jobs": [j.raw for j in jobs.read(c.jobs_path) if j.active],
            }
            for c in colls
        ],
    }
    return json.dumps(payload, indent=2, sort_keys=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", help="workspace root (default $DREAMS_ROOT or ~/dreams)")
    ap.add_argument("--collection", action="append", default=[],
                    help="include a non-open collection by name (repeatable)")
    ap.add_argument("--all", action="store_true", help="include every collection cloned here")
    ap.add_argument("--ready", metavar="PHASE", choices=project.PHASES,
                    help="show only projects whose gate clears them for PHASE")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--comfyui", default=comfy.DEFAULT_URL)
    ap.add_argument("--no-comfyui", action="store_true", help="skip the live queue check")
    args = ap.parse_args(argv)

    root = coll_mod.workspace_root(args.root)
    if not root.is_dir():
        print(f"workspace root not found: {root}", file=sys.stderr)
        return 2

    colls = coll_mod.discover(root, include=args.collection, all_visible=args.all)
    snap = (comfy.QueueSnapshot(skipped=True) if args.no_comfyui
            else comfy.snapshot(args.comfyui))

    if args.json:
        print(render_json(colls, snap))
        return 0

    if not colls:
        print(f"no collections visible under {root}")
        print("(private collections need --collection private, and must be cloned here)")
        return 0

    print(render_text(colls, snap, args.ready), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
