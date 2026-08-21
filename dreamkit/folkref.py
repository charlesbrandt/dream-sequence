"""Resolve ``person:``/``locus:`` refs against folk's ``render`` subcommand.

A dream frame names a figure two ways: a bare name (a local
``<project>/cast/<name>.md``) or a ``person:<slug>`` ref whose identity lives
in a folk collection. A ``locus:`` key names the setting, also from folk. This
module is the only place the toolkit talks to folk; ``frames.py`` consumes the
dicts it returns and knows nothing about subprocesses.

Resolution shells out to ``folk render --format dream <ref> -C <collection>
--json`` (plus ``--checkpoint <name>`` when a frame asks for one -- folk's
``docs/design/appearance-checkpoints.md``, e.g. a character's age-7 state)
and parses the JSON on stdout. Output is deterministic on unchanged input, so
a compile is reproducible. Results are cached per (collection, ref,
checkpoint) for one compile run; ``clear_cache()`` resets the cache, and
``compile.py`` calls it before every run so nothing from a previous compile
leaks into the next.

The description field is the authoritative text: frames.py folds it into the
prompt verbatim. Everything else (tags, associations, defining_moments) is
carried along in the dict but not currently rendered.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess

_CACHE: dict[tuple[str, str, str], dict] = {}

_PREFIXES = ("person", "locus")


def clear_cache() -> None:
    """Drop all cached resolutions. Called at the start of every compile run."""
    _CACHE.clear()


def _bin() -> str:
    """The folk executable. Honored by FOLK_BIN so tests can substitute a stub."""
    name = os.environ.get("FOLK_BIN") or "folk"
    found = shutil.which(name)
    if not found:
        raise RuntimeError(
            f"folk executable not found: {name!r} (install folk or set FOLK_BIN)"
        )
    return found


def _collection_for(explicit: str | None) -> str:
    """Which folk collection to resolve against.

    Each dreams collection has its own folk collection (``dreams-<name>``,
    per ``docs/design/folk-integration.md``) — there is no longer one global
    default, because a collection's folk data must carry that collection's
    own visibility, not whichever one happened to be built first. That
    default is for figures a model invents; a project whose cast are
    characters from a real book instead overrides it via ``config.yaml``'s
    ``folk_collection:``, naming the collection that already owns them (an
    agent may reference an entity there but not mint one — see
    ``folk-integration.md``'s "Who may mint an entity"). ``compile.py``
    resolves this from the project being compiled; a caller that has no
    project context must set ``FOLK_COLLECTION`` or pass one explicitly.
    Failing loudly here beats silently resolving against the wrong
    collection's data.
    """
    collection = explicit or os.environ.get("FOLK_COLLECTION")
    if not collection:
        raise RuntimeError(
            "no folk collection specified — pass collection=... or set "
            "FOLK_COLLECTION (compile.py derives dreams-<collection-name> "
            "automatically; direct callers must do the same)"
        )
    return collection


def folk_collection_for(collection: str, config: dict) -> str:
    """The folk collection a project's refs resolve against: config.yaml's
    ``folk_collection``, else ``dreams-<collection>`` (folk-integration.md).
    Shared by compile.py and dreamkit/delegation.py so they cannot disagree."""
    return str(config.get("folk_collection") or f"dreams-{collection}")


def resolve(ref: str, collection: str | None = None, checkpoint: str | None = None) -> dict:
    """Resolve ``person:<slug>`` or ``locus:<slug>`` to its folk JSON dict.

    ``checkpoint``, when given, selects a named ``## Appearance: <name>``
    state instead of the base section (folk's appearance-checkpoints.md) --
    e.g. a character at a specific age. Folded into the cache key alongside
    ref/collection so a compile that requests two different checkpoints for
    the same figure (different frames, different chapters) never returns one
    frame's data to the other.

    Raises RuntimeError, always naming the ref (and checkpoint, when one was
    requested), when folk exits non-zero, the JSON is malformed, the
    returned kind does not match the ref's prefix, or the description is
    empty. Never returns None.
    """
    collection = _collection_for(collection)
    key = (collection, ref, checkpoint or "")
    if key in _CACHE:
        return _CACHE[key]

    prefix, _, slug = ref.partition(":")
    if prefix not in _PREFIXES or not slug:
        raise ValueError(
            f"not a folk ref: {ref!r} (expected person:<slug> or locus:<slug>)"
        )

    cmd = [_bin(), "-C", collection, "render", "--format", "dream", ref, "--json"]
    if checkpoint:
        cmd += ["--checkpoint", checkpoint]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or f"exit {result.returncode}"
        ref_desc = f"{ref} (checkpoint {checkpoint!r})" if checkpoint else ref
        raise RuntimeError(f"folk: {ref_desc} did not resolve: {detail}")

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"folk: {ref} returned malformed JSON: {exc.msg} (stdout: {result.stdout!r})"
        ) from exc

    if not isinstance(data, dict):
        raise RuntimeError(
            f"folk: {ref} returned {type(data).__name__}, expected a JSON object"
        )
    if data.get("kind") != prefix:
        raise RuntimeError(
            f"folk: {ref} returned kind {data.get('kind')!r}, expected {prefix!r}"
        )
    if not str(data.get("description") or "").strip():
        raise RuntimeError(f"folk: {ref} returned an empty description")

    _CACHE[key] = data
    return data
