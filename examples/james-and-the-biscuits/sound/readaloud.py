#!/usr/bin/env python3
"""Re-renders the film with shots long enough for the whole page to be read.

The blockout code is imported and only the shot lengths are changed; nothing in
renders/blockout is touched.

    readaloud.py                 every "long" version of mix.py whose narration exists
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "blockout"))

import mix  # noqa: E402
import render  # noqa: E402

_by_id = {slug[:2]: (slug, secs, fn) for slug, secs, fn in render.SHOTS}
SHOTS = [_by_id[i] for i in mix.cues.ORDER if i in _by_id]  # the quiet shot before the doors


def main():
    out = mix.R / "video"
    wanted = sys.argv[1:]  # render.main() overwrites sys.argv below
    for name, version in mix.VERSIONS.items():
        if not version.get("long") or (wanted and name not in wanted):
            continue
        try:
            secs = mix.lengths(version)
        except (KeyError, FileNotFoundError) as e:
            print(f"{name}: skipped, missing {e}")
            continue
        render.OUT = out
        render.SHOTS = [(slug, secs[slug[:2]], fn) for slug, _, fn in SHOTS]
        print(name, {k: v for k, v in secs.items()}, flush=True)
        sys.argv = ["render.py", "--no-check", "--name", name]
        render.main()


if __name__ == "__main__":
    main()
