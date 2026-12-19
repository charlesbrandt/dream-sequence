"""Per-user settings: where your render server is and how to reach it.

Nothing about a particular machine belongs in this repository. Settings come
from, in order of precedence:

1. the environment (``DREAMS_COMFYUI_URL``, ``DREAMS_SSH_HOST``,
   ``DREAMS_MODELS_DIR``),
2. a YAML file, ``$DREAMS_CONFIG`` or ``~/.config/dreams/config.yaml``,
3. the built-in defaults below.

Example ``~/.config/dreams/config.yaml``::

    comfyui_url: http://gpu-box.local:8188
    ssh_host: gpu-box          # optional: lets preflight size-check model files
    models_dir: ~/ComfyUI/models

The defaults assume a ComfyUI on this machine and no SSH access. With no
``ssh_host``, preflight can still tell that a model file is visible to ComfyUI
but cannot tell whether a download finished, and says so.
"""

from __future__ import annotations

import os
from pathlib import Path

DEFAULTS = {
    "comfyui_url": "http://127.0.0.1:8188",  # ComfyUI's own default port
    "ssh_host": "",
    "models_dir": "",
}
_ENV = {
    "comfyui_url": "DREAMS_COMFYUI_URL",
    "ssh_host": "DREAMS_SSH_HOST",
    "models_dir": "DREAMS_MODELS_DIR",
}


def config_path() -> Path:
    override = os.environ.get("DREAMS_CONFIG")
    return Path(override).expanduser() if override else Path.home() / ".config/dreams/config.yaml"


def _from_file() -> dict:
    path = config_path()
    if not path.is_file():
        return {}
    from . import yamlio
    return yamlio.load(path) or {}


def get(key: str) -> str:
    """The setting *key* as a string; unset means the default."""
    if key not in DEFAULTS:
        raise KeyError(key)
    if _ENV[key] in os.environ:
        return os.environ[_ENV[key]]
    value = _from_file().get(key)
    return DEFAULTS[key] if value is None else str(value)
