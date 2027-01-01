#!/usr/bin/env python3
"""End-to-end test of mocap.py on open data only: nothing private is read.

    harness.py [--cmu DIR] [--work DIR] [--case NAME ...] [--submit]

Renders test videos from CMU mocap on clay bodies (synth.py), runs the real
pipeline on them and scores the result against the truth (score.py). CMU's data
is free to use (mocap.cs.cmu.edu); --cmu is the folder of the BVH conversion that
holds 001/, 002/, ... (see references/motions.md for where to get it).
Rendered videos and finished captures are reused, so a rerun after a change to
the post-processing takes seconds and no render host.
"""
import argparse, json, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mocap  # noqa: E402
import pose_check  # noqa: E402
import score  # noqa: E402

CASES = {
    # two people walk up to each other and shake hands: they start far apart and end close
    "handshake": {"clips": ["018/18_01", "019/19_01"], "seconds": 2.5},
    # holding hands and walking: close together throughout
    "holding-hands": {"clips": ["022/22_08", "023/23_08"], "seconds": 1.8},
    # one of them leaves and comes back: tests presence and identity
    "leaves": {"clips": ["018/18_08", "019/19_08"], "seconds": 4, "hide": ["2:1.2-2.6"]},
}


def build_video(case: dict, cmu: Path, folder: Path) -> Path:
    video, truth = folder / "video.mp4", folder / "truth.json"
    stamp = folder / "case.json"
    want = json.dumps(case, sort_keys=True)
    if video.is_file() and truth.is_file() and stamp.is_file() and stamp.read_text() == want:
        return video
    shutil.rmtree(folder / "frames", ignore_errors=True)
    clips = [cmu / f"{c}.bvh" for c in case["clips"]]
    for c in clips:
        if not c.is_file():
            raise SystemExit(f"missing {c}; point --cmu at the CMU BVH folder")
    extra = [x for h in case.get("hide", []) for x in ("--hide", h)]
    mocap.blender("synth.py", folder, "--clips", ",".join(map(str, clips)),
                  "--seconds", case["seconds"], *extra, factory=False)
    mocap.sh(["ffmpeg", "-v", "error", "-y", "-framerate", "30", "-i", folder / "frames/%04d.png",
              "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", video])
    stamp.write_text(want)
    return video


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cmu", type=Path, default=Path("~/dreams/motion-library/cmu/data"))
    ap.add_argument("--work", type=Path, default=Path("~/.cache/dreams-mocap-harness"))
    ap.add_argument("--case", action="append", choices=CASES, help="default: all")
    ap.add_argument("--submit", action="store_true", help="queue this run on this machine and return")
    a = ap.parse_args()
    if a.submit:
        queue = mocap.config.get("mocap_local_queue")
        if not queue:
            raise SystemExit("--submit needs mocap_local_queue in the settings")
        rest = [x for x in sys.argv[1:] if x != "--submit"]
        mocap.sh([*mocap.shlex.split(queue.replace("{label}", "mocap-harness")),
                  sys.executable, Path(__file__).resolve(), *rest])
        return
    cmu, work = a.cmu.expanduser().resolve(), a.work.expanduser().resolve()
    results = {}
    for name in a.case or CASES:
        folder = work / name
        folder.mkdir(parents=True, exist_ok=True)
        print(f"\n=== {name}", flush=True)
        try:
            video = build_video(CASES[name], cmu, folder)
            out = folder / "out"
            cmd = [sys.executable, HERE / "mocap.py", "run", video, out, "--people", "4",
                   "--fov", json.loads((folder / "truth.json").read_text())["fov"]]
            mocap.sh(cmd)
            report = score.score(score.load_capture(out), score.load_truth(folder / "truth.json"))
            report["failures"] = score.failures(report)
            rig_pose = folder / "pose.npz"       # exported from a rigged blend by pose_export.py, if there is one
            if rig_pose.is_file():
                checks, skipped = pose_check.run_all(pose_check.Pose.load(rig_pose))
                report["pose_checks"] = pose_check.report(checks, skipped)
                report["failures"] += pose_check.failures(checks)
        except (subprocess.CalledProcessError, ValueError) as e:
            report = {"failures": [f"did not finish: {e}"]}
        (folder / "report.json").write_text(json.dumps(report, indent=1))
        results[name] = report
    print()
    for name, report in results.items():
        print(f"{'FAIL' if report['failures'] else 'ok  '}  {name}: " + json.dumps(
            {k: v for k, v in report.items() if k not in ("per_person", "failures")}))
        for f in report["failures"]:
            print("        " + f)
    print(f"reports and overlays under {work}")
    raise SystemExit(1 if any(r["failures"] for r in results.values()) else 0)


if __name__ == "__main__":
    main()
