#!/usr/bin/env python3
"""Runs on the render host. Queues the jobs in a JSON file one at a time; restartable.

    setsid nohup python3 -u runner.py jobs.json >> runner.log 2>&1 </dev/null &
A file named STOP beside the script ends it after the current job.
"""
import os
import json
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
API = os.environ.get("DREAMS_COMFYUI_URL", "http://127.0.0.1:8188")
RESULTS = HERE / "results.jsonl"


def call(path, data=None):
    req = urllib.request.Request(API + path, json.dumps(data).encode() if data is not None else None,
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read()
    return json.loads(body) if body else {}


def available_gb():
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable"):
            return int(line.split()[1]) / 1e6


def main():
    done = set()
    if RESULTS.exists():
        done = {r["name"] for r in map(json.loads, RESULTS.read_text().splitlines()) if r["ok"]}
    for job in json.loads((HERE / sys.argv[1]).read_text()):
        if job["name"] in done:
            continue
        if (HERE / "STOP").exists():
            break
        # Wait for other people's work. ComfyUI's own cache is not a reason to wait:
        # it evicts that itself. A loaded Ollama model is someone else's memory.
        while True:
            q = call("/queue")
            if not q["queue_running"] and not q["queue_pending"]:
                with urllib.request.urlopen(os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/ps", timeout=30) as r:
                    others = json.load(r)["models"]
                if not others or available_gb() > 45:
                    break
            print(f"waiting: queue busy, or Ollama loaded with {available_gb():.0f} GB available", flush=True)
            time.sleep(60)
        start, ok, note = time.time(), False, ""
        try:
            pid = call("/prompt", {"prompt": job["graph"]})["prompt_id"]
            while True:
                h = call("/history/" + pid)
                if pid in h:
                    status = h[pid]["status"]
                    ok = status["status_str"] == "success"
                    note = "" if ok else json.dumps(status["messages"][-1])[:600]
                    break
                if time.time() - start > 1800:
                    note = "timed out; left running"
                    break
                time.sleep(2)
        except Exception as e:  # a bad job must not stop the queue
            note = repr(e) + (e.read().decode()[:600] if hasattr(e, "read") else "")
        rec = {"name": job["name"], "ok": ok, "secs": round(time.time() - start, 1), "note": note}
        with RESULTS.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        print(rec, flush=True)
    call("/free", {"unload_models": True, "free_memory": True})
    print("done", flush=True)


if __name__ == "__main__":
    main()
