"""The ComfyUI HTTP surface.

Two halves with deliberately opposite error behaviour:

* **reading the queue** (``snapshot``) is purely advisory -- the job ledger is
  the record of truth across sessions and machines, and the queue only says what
  is happening right now. Every failure degrades to "unknown" rather than
  raising, because the render host being unreachable must never stop ``status.py`` from
  reporting;
* **driving a render** (``submit``, ``history``, ``fetch``, ``upload_image``)
  raises on failure. A render that cannot reach the server has not happened, and
  pretending otherwise would put a lie in the ledger.
"""

from __future__ import annotations

import json
import mimetypes
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from . import config

DEFAULT_URL = config.get("comfyui_url")


@dataclass
class QueueSnapshot:
    reachable: bool = False
    error: str = ""
    skipped: bool = False  # caller passed --no-comfyui; absence is not a failure
    running: dict[str, float] = field(default_factory=dict)  # prompt_id -> elapsed s
    pending: set[str] = field(default_factory=set)

    def elapsed(self, prompt_id: str) -> float | None:
        return self.running.get(prompt_id)


def snapshot(url: str = DEFAULT_URL, timeout: int = 5) -> QueueSnapshot:
    snap = QueueSnapshot()
    try:
        with urllib.request.urlopen(f"{url}/queue", timeout=timeout) as resp:
            data = json.load(resp)
    except (urllib.error.URLError, OSError, ValueError, TimeoutError) as exc:
        snap.error = str(exc)
        return snap

    snap.reachable = True
    now = time.time()
    for item in data.get("queue_running", []):
        prompt_id, meta = _item_id_and_meta(item)
        if not prompt_id:
            continue
        created = (meta or {}).get("create_time", 0) / 1000 or now
        snap.running[prompt_id] = max(0.0, now - created)
    for item in data.get("queue_pending", []):
        prompt_id, _ = _item_id_and_meta(item)
        if prompt_id:
            snap.pending.add(prompt_id)
    return snap


def _item_id_and_meta(item) -> tuple[str, dict]:
    """Queue entries are positional lists: [number, prompt_id, workflow, meta]."""
    if not isinstance(item, list) or len(item) < 2:
        return "", {}
    prompt_id = item[1] if isinstance(item[1], str) else ""
    meta = item[3] if len(item) > 3 and isinstance(item[3], dict) else {}
    return prompt_id, meta


# --------------------------------------------------------------------------
# Driving a render. These raise; see the module docstring.
# --------------------------------------------------------------------------


class ComfyError(RuntimeError):
    """The server refused or could not be reached."""


def submit(workflow: dict, url: str = DEFAULT_URL, timeout: int = 30) -> str:
    """Queue a workflow, returning its prompt_id.

    A rejected workflow comes back as an HTTP 400 whose body names the offending
    node -- that body is the useful part, so it is carried into the exception
    rather than being swallowed by a bare status code.
    """
    payload = json.dumps({"prompt": workflow}).encode()
    request = urllib.request.Request(
        f"{url}/prompt", data=payload, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:2000]
        raise ComfyError(f"rejected ({exc.code}): {detail}") from exc
    except (urllib.error.URLError, OSError, ValueError, TimeoutError) as exc:
        raise ComfyError(f"submit failed: {exc}") from exc

    prompt_id = body.get("prompt_id")
    if not prompt_id:
        raise ComfyError(f"no prompt_id in response: {body}")
    return str(prompt_id)


def history(prompt_id: str, url: str = DEFAULT_URL, timeout: int = 15) -> dict | None:
    """The finished job record, or None while it is still queued or running.

    Transient network drops during a multi-hour poll return None rather than
    raising -- a dropped packet is not a failed render.
    """
    try:
        with urllib.request.urlopen(f"{url}/history/{prompt_id}", timeout=timeout) as response:
            data = json.load(response)
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return None
    entry = data.get(prompt_id)
    return entry if isinstance(entry, dict) else None


def job_failed(job: dict) -> str:
    """The error text for a finished job, or "" when it succeeded."""
    status = job.get("status") or {}
    if status.get("status_str") == "error" or status.get("completed") is False:
        for kind, payload in status.get("messages") or []:
            if kind == "execution_error" and isinstance(payload, dict):
                node = payload.get("node_type", "?")
                message = payload.get("exception_message", "")
                return f"{node}: {message}"[:500]
        return str(status.get("status_str") or "error")[:500]
    return ""


def outputs(job: dict) -> list[dict]:
    """Every artifact a finished job produced, across node types.

    ComfyUI files them under different keys by node: ``images`` for SaveImage,
    ``videos`` for SaveVideo, ``gifs`` for VideoHelperSuite, ``audio`` for audio
    savers. Missing one silently loses the render even though the job succeeded.
    """
    found: list[dict] = []
    for node_output in (job.get("outputs") or {}).values():
        for key in ("images", "videos", "gifs", "audio"):
            for item in node_output.get(key) or []:
                if isinstance(item, dict) and item.get("filename"):
                    found.append(item)
    return found


def fetch(item: dict, dest_dir: Path, url: str = DEFAULT_URL, timeout: int = 300) -> Path:
    """Download one output artifact into *dest_dir*, returning its path."""
    query = urllib.parse.urlencode({
        "filename": item["filename"],
        "subfolder": item.get("subfolder", ""),
        "type": item.get("type", "output"),
    })
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / Path(item["filename"]).name
    try:
        with urllib.request.urlopen(f"{url}/view?{query}", timeout=timeout) as response:
            dest.write_bytes(response.read())
    except (urllib.error.URLError, OSError, ValueError, TimeoutError) as exc:
        raise ComfyError(f"could not fetch {item['filename']}: {exc}") from exc
    return dest


def upload_image(path: Path, url: str = DEFAULT_URL, timeout: int = 120) -> str:
    """Upload a local image, returning the name ComfyUI knows it by.

    Written as a multipart body by hand so the toolkit stays stdlib-only.
    """
    if not path.exists():
        raise ComfyError(f"no such image: {path}")

    boundary = f"----dreamkit{uuid.uuid4().hex}"
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    body = b"".join([
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="image"; filename="{path.name}"\r\n'.encode(),
        f"Content-Type: {content_type}\r\n\r\n".encode(),
        path.read_bytes(),
        f"\r\n--{boundary}--\r\n".encode(),
    ])
    request = urllib.request.Request(
        f"{url}/upload/image",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.load(response)
    except (urllib.error.URLError, OSError, ValueError, TimeoutError) as exc:
        raise ComfyError(f"upload failed for {path.name}: {exc}") from exc

    name = payload.get("name")
    if not name:
        raise ComfyError(f"upload returned no name: {payload}")
    subfolder = payload.get("subfolder") or ""
    return f"{subfolder}/{name}" if subfolder else str(name)
