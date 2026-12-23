#!/bin/sh
# After the effect/music queue and Maya1: the video-to-audio comparison.
cd "$(dirname "$0")"
while pgrep -f "runner.py jobs|[m]aya\.sh" >/dev/null; do sleep 60; done
python3 -u runner.py watch.json
