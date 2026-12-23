#!/usr/bin/env python3
"""Video-to-audio comparison: LTX-2.5 watches each shot and makes its own sound.

    watch.py     cuts the shots from the film, uploads them, writes watch.json for runner.py
"""
import json
import os
import subprocess
import tempfile
import urllib.request
import uuid
from pathlib import Path

import graphs
from cues import ORDER, ORIGINAL
from mix import FILM

API = os.environ.get("DREAMS_COMFYUI_URL", "http://127.0.0.1:8188")

HEARD = {
    "01": "A sleeping cat in a small quiet apartment full of books: soft breathing, a radiator ticking, faint traffic.",
    "02": "A cat padding across old wooden floorboards, soft footsteps, a short friendly trill.",
    "03": "A muffled city street through a window, a car passing, a pigeon cooing, a cat purring.",
    "04": "A knock and a door opening, friends arriving with rustling paper bags, cheerful greetings.",
    "05": "A small busy kitchen: a knife on a cutting board, dough slapped and folded, bowls clinking, laughter.",
    "06": "A cat kneading a cushion with a loud contented purr, dough being folded in the kitchen.",
    "07": "A ceramic plate set down on a wooden table, a soft clink, butter melting.",
    "08": "Friends eating together, murmured conversation, warm laughter, plates clinking.",
    "09": "Friends saying goodbye in an echoing stairwell, footsteps going down stairs, a door closing.",
    "10": "A very quiet apartment at night, a sleeping cat breathing, a faraway siren.",
}


def upload(path):
    b = uuid.uuid4().hex
    body = (f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="{path.name}"\r\n'
            f"Content-Type: video/mp4\r\n\r\n").encode() + path.read_bytes()
    body += f'\r\n--{b}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n--{b}--\r\n'.encode()
    req = urllib.request.Request(API + "/upload/image", body, {"Content-Type": f"multipart/form-data; boundary={b}"})
    return json.load(urllib.request.urlopen(req))["name"]


def main():
    jobs, start = [], ORIGINAL["00"]
    with tempfile.TemporaryDirectory() as tmp:
        for shot in ORDER[1:]:  # as they play; ORDER[0] is the title card
            secs, prompt = ORIGINAL[shot], HEARD[shot]
            frames = int(secs * 24 - 1) // 8 * 8 + 1
            part = Path(tmp) / f"james-sound-shot{shot}.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(start), "-i", FILM, "-frames:v", str(frames),
                            "-vf", "crop=1152:768:0:0,scale=576:384", "-an", "-c:v", "libx264", "-crf", "16", part], check=True)
            name = upload(part)
            for k in range(3):
                out = f"sound/watch/shot{shot}-{k}"
                jobs.append({"name": out, "graph": graphs.watch(name, prompt, 3000 + k, frames, out)})
            start += secs
    Path("watch.json").write_text(json.dumps(jobs))
    print(len(jobs), "jobs")


if __name__ == "__main__":
    main()
