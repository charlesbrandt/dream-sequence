"""Reading the creative text: config + frames + cast, resolved into prompt text.

This is stage 3→4 of the pipeline (draft → compile). It is deliberately the only
place that knows how a frame's frontmatter and prose become the strings an engine
sees -- the adapters take those strings and know nothing about markdown.

The assembly rules were reverse-engineered from, and verified byte-for-byte
against, the per-project ``compile.py`` this module replaces.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import folkref, imgsize, yamlio

try:
    import yaml
except ImportError:  # pragma: no cover - environment-dependent
    yaml = None

# Frontmatter fields folded into the positive prompt, in this order. The order
# is part of the compiled output, so changing it rewrites every prompt file.
SCENE_FIELDS = ("time", "camera", "lighting")

# `shot:` values that expand to a standard framing phrase (see _load_shot /
# build_text). A frame may also write any other string here -- it folds in
# verbatim, same as camera: prose -- but a project shooting people in poses
# gets an explicit, repeatable way to vary distance instead of restating
# "full-body shot, entire figure visible head to toe" by hand every time (and
# getting it wrong, which is exactly how the diagnostic-pose-safe aspect-ratio
# bug picked up its compounding cause: `camera: medium shot` alongside a
# full-body pose reference). See pose-conditioning.md for the incident.
SHOT_TYPES = {
    "full_body": "full-body shot, entire figure visible head to toe",
    "medium": "medium shot, waist-up framing",
    "close_up": "close-up shot, head and shoulders",
    "wide": "wide establishing shot, figure small in frame",
}

# Cast traits folded into the "figure:" clause, in this order.
CAST_FIELDS = (
    ("posture", "default"),
    ("posture", "face"),
    ("traits", "build"),
    ("traits", "wardrobe"),
    ("traits", "hair"),
)

DEFAULT_NEGATIVES = ("watermark", "text", "signature", "blurry", "oversaturated")

DEFAULT_SEED = 284719
DEFAULT_ASPECT = "16:9"


@dataclass
class PromptText:
    """The strings an engine is given. Adapters map these onto their own nodes."""

    style: str = ""      # short tag list -- clip_l and friends
    positive: str = ""   # the long description -- t5xxl and friends
    negative: str = ""   # comma-separated; ignored by engines that have no negative


@dataclass
class Scene:
    """One frame file, parsed. A 'frame' is a still or a shot, per the project."""

    slug: str
    path: Path
    index: int                              # position in sorted order -- drives the seed
    front: dict = field(default_factory=dict)
    body: str = ""
    cast: list[dict] = field(default_factory=list)
    locus_desc: str = ""                    # resolved setting, from folk ("" if none)
    pose: dict = field(default_factory=dict)  # {image, type, estimator, weight, resolution} or {} -- see _load_pose
    shot: str = ""                          # SHOT_TYPES key or free prose, "" if unset -- see _load_shot
    portal: dict = field(default_factory=dict)  # {mask, prompt, palette, palette_hex} or {mask, prompt, regions: [{name, mask, palette, palette_hex}, ...]} or {} -- see _load_portal
    # Input this frame declared that did not reach the prompt. Not fatal --
    # the frame still renders -- but never silent: a direction that vanishes
    # between the frame file and the encoder is the hardest kind of bug to
    # see, because the render looks fine and is simply not what was asked for.
    warnings: list[str] = field(default_factory=list)


def parse_md(path: Path) -> tuple[dict, str]:
    """Split a YAML-frontmatter markdown file into (frontmatter, body)."""
    if yaml is None:
        raise RuntimeError("PyYAML is required to read frames")
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}, text.strip()
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text.strip()
    front = yaml.safe_load(parts[1]) or {}
    if not isinstance(front, dict):
        raise ValueError(f"{path}: frontmatter must be a mapping")
    return front, parts[2].strip()


def aspect_to_dims(aspect: str, base: int = 1024) -> tuple[int, int]:
    """'21:9' -> (1568, 672): area ~= base^2, both sides rounded to a multiple of 8."""
    w, h = (int(part) for part in aspect.split(":"))
    scale = base / ((w * h) ** 0.5)
    return round(w * scale / 8) * 8, round(h * scale / 8) * 8


def load_config(project: Path) -> dict:
    path = project / "config.yaml"
    return yamlio.load(path) if path.exists() else {}


def load_scenes(project: Path, slug_filter: str | None = None,
                config: dict | None = None,
                folk_collection: str | None = None) -> list[Scene]:
    """Every frame in a project, in file order, with its cast resolved.

    ``index`` is assigned before filtering, so rendering one frame gives it the
    same seed it would get in a full batch. ``folk_collection`` is the folk
    collection this project's ``person:``/``locus:`` refs resolve against —
    each dreams collection has its own (``dreams-<name>``, per
    ``docs/design/folk-integration.md``) for figures a model invents, or a
    project may override it in ``config.yaml`` (``folk_collection:``) to point
    at an existing folk collection instead, when its cast are characters from
    a real book rather than dream-original figures. The caller resolves which
    one applies and passes it in, since frames.py has no notion of which
    project it was loaded from otherwise.
    """
    frames_dir = project / "frames"
    if not frames_dir.is_dir():
        return []

    scenes: list[Scene] = []
    for index, path in enumerate(sorted(frames_dir.glob("*.md"))):
        if slug_filter and slug_filter not in path.stem:
            continue
        front, body = parse_md(path)
        scene = Scene(slug=path.stem, path=path, index=index, front=front, body=body)
        scene.cast = _load_cast(project, front, scene.warnings, folk_collection)
        scene.locus_desc = _load_locus_desc(front, config or {}, folk_collection)
        scene.pose = _load_pose(front, scene.warnings)
        scene.shot = _load_shot(front)
        scene.portal = _load_portal(front, config or {})
        _check_pose_shot(scene)
        scenes.append(scene)
    return scenes


def _check_pose_shot(scene: Scene) -> None:
    """A frame with ``pose:`` needs the whole reference figure in frame.

    Not an adapter capability check (that's compile.py's job, same as the
    ``pose_controlnet``/``POSE_PREPROCESSORS`` checks) -- this is a frame-text
    consistency check, the same kind ``_load_pose`` already does for a missing
    image path. Found the hard way: ``diagnostic-pose-safe`` declared
    ``camera: medium shot`` alongside a full-body pose reference and nothing
    caught it, compounding an aspect-ratio bug into a completely lost pose.
    Defaults rather than refuses -- a still-compiling warning, not a problem.
    """
    if not scene.pose:
        return
    if not scene.shot:
        scene.shot = "full_body"
        scene.warnings.append(
            "pose: declared without shot: — defaulted to shot: full_body "
            "(pose conditioning needs the whole reference visible)")
    elif scene.shot != "full_body":
        scene.warnings.append(
            f"pose: declared with shot: {scene.shot!r} — pose conditioning "
            "needs the whole reference visible; expected shot: full_body")


def _load_locus_desc(front: dict, config: dict, folk_collection: str | None = None) -> str:
    """The setting for this frame: frame ``locus:`` wins, else config.yaml.

    Accepts ``locus:<slug>`` or a bare ``<slug>``; either way the ref is
    resolved from folk and its description folded into the prompt verbatim,
    followed by ``appearance_text`` when folk has one for this locus (same
    ``## Appearance`` mechanism as a person; see ``_load_folk_figure``).
    """
    value = front.get("locus") or config.get("locus")
    if not value:
        return ""
    ref = str(value) if str(value).startswith("locus:") else f"locus:{value}"
    data = folkref.resolve(ref, collection=folk_collection)
    desc = str(data.get("description") or "")
    appearance = str(data.get("appearance_text") or "")
    if appearance:
        return f"{desc} {appearance}" if desc else appearance
    return desc


def _load_pose(front: dict, warnings: list[str] | None = None) -> dict:
    """Frame-level ControlNet reference: ``pose: {image, type, estimator, weight, resolution}``.

    ``image`` is a project-relative path to a reference photo, resolved and
    uploaded the same way ``first_frame``/``last_frame`` are. ``type`` picks
    the ControlNet conditioning category (default ``openpose`` -- the only one
    wired so far). ``estimator`` picks which preprocessor node produces it
    within that category (default: adapter's choice, see
    ``adapters.DEFAULT_POSE_ESTIMATOR`` -- currently ``dwpose``, verified
    better than ``openpose`` for hand/finger accuracy; both are selectable, see
    ``adapters.POSE_PREPROCESSORS``). ``weight`` is the ControlNet strength
    (default 0.8 -- 1.0 desaturates the render across the full denoise range,
    see pose-conditioning.md). ``resolution`` is the preprocessor's own working
    resolution, separate from the render canvas (default 512; 768 verified
    better for small hand keypoints). Whether the compiling adapter actually
    honours any of this is an adapter capability, not a frame-text concern, so
    it is not checked here -- see the ``pose_controlnet`` check in ``compile.py``.
    """
    warnings = warnings if warnings is not None else []
    value = front.get("pose")
    if not value:
        return {}
    if not isinstance(value, dict) or not value.get("image"):
        warnings.append("pose: declared without an image path — ignored")
        return {}
    return {
        "image": str(value["image"]),
        "type": str(value.get("type") or "openpose"),
        "estimator": str(value.get("estimator") or ""),
        "weight": float(value.get("weight", 0.8)),
        "resolution": int(value.get("resolution") or 512),
    }


def load_palette(config: dict) -> list[dict]:
    """config.yaml's ``palette:`` entries, normalized to ``[{"hex", "name"}]``.

    Today's format is a flat ``"#HEX  # comment"`` list -- but that trailing
    text is a real YAML comment, stripped before this module ever sees it, so
    a flat entry carries no retrievable name. A ``{hex, name}`` mapping does.
    Both compile; only the second can be referenced by ``portal.palette`` (see
    ``resolve_palette_entry``) -- same backwards-compatibility posture as
    ``render-robustness-and-fidelity.md`` B1.
    """
    out: list[dict] = []
    for entry in config.get("palette") or []:
        if isinstance(entry, dict):
            out.append({"hex": str(entry.get("hex") or ""), "name": str(entry.get("name") or "")})
        else:
            out.append({"hex": str(entry), "name": ""})
    return out


def resolve_palette_entry(config: dict, name: str) -> str:
    """The hex value config.yaml's ``palette:`` names *name*, or raise.

    An unresolvable name is exactly the class of silently-discarded input this
    pipeline refuses elsewhere (``compile_scene``'s docstring; see
    ``folkref.resolve`` for the same posture on an unresolvable folk ref).
    """
    for entry in load_palette(config):
        if entry["name"] and entry["name"] == name:
            return entry["hex"]
    known = ", ".join(e["name"] for e in load_palette(config) if e["name"]) or "(none named)"
    raise ValueError(
        f"palette entry {name!r} does not match any named config.yaml palette entry; "
        f"known: {known}")


def load_aesthetic(config: dict) -> list[dict]:
    """config.yaml's ``aesthetic:`` entries, normalized to ``[{"text", "lighting"}]``.

    A plain string is the common case and carries ``lighting: False``.
    ``{text, lighting: true}`` declares a phrase as lighting-specific -- film
    format/grain describes the whole image, but lighting condition is often
    exactly what a portal region needs to *contradict* (see
    portal-frames.md's "Also worth carrying forward" finding). Declared, not
    inferred from the string: guessing "lighting-specific" from prose would be
    the same posture this repo avoids for ``portal:`` itself.
    """
    out: list[dict] = []
    for entry in config.get("aesthetic") or []:
        if isinstance(entry, dict):
            out.append({"text": str(entry.get("text") or ""), "lighting": bool(entry.get("lighting"))})
        else:
            out.append({"text": str(entry), "lighting": False})
    return out


def _load_portal_region(value: dict, config: dict, *, where: str) -> dict:
    mask = value.get("mask")
    if not (isinstance(mask, list) and len(mask) == 4):
        raise ValueError(f"{where}.mask must be four ints: [x0, y0, x1, y1]")
    palette_name = str(value.get("palette") or "")
    if not palette_name:
        raise ValueError(f"{where}.palette is required (a config.yaml palette entry name)")
    return {
        "name": str(value.get("name") or ""),
        "mask": [int(v) for v in mask],
        "palette": palette_name,
        "palette_hex": resolve_palette_entry(config, palette_name),
    }


def _load_portal(front: dict, config: dict) -> dict:
    """Frame-level ``portal:`` block: a masked region showing a different scene.

    ``mask`` is four ints (x0, y0, x1, y1) in this frame's own canvas pixels --
    the region a repair pass inpaints, always required. ``prompt`` describes
    only the far-side environment, never the figure -- the repair pass
    (``build_portal_repair_text``) adds the cast clauses itself so the
    character description cannot drift between the base and repair passes.

    Checking that region is either one flat comparison (``palette:``, a
    config.yaml palette entry name) or several independently-verified
    sub-regions (``regions:``, each its own ``{name, mask, palette}`` within
    the outer ``mask``) -- never both, since a flat ``palette`` would then be
    unused input nothing reads, the exact silently-ignored-declaration this
    repo refuses elsewhere. A single mask/prompt/check treats a portal as one
    color, but ground and sky are two different colors under one doorway; see
    docs/design/portal-frames.md's "ground and sky resisted the fix
    differently" open question -- ``regions:`` exists so each half gets its
    own check instead of one dominant-color average blurring both together.
    """
    value = front.get("portal")
    if not value:
        return {}
    if not isinstance(value, dict):
        raise ValueError("portal: must be a mapping with mask, prompt, and palette or regions")
    mask = value.get("mask")
    if not (isinstance(mask, list) and len(mask) == 4):
        raise ValueError("portal.mask must be four ints: [x0, y0, x1, y1]")
    prompt = str(value.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("portal.prompt is required")

    palette_name = value.get("palette")
    regions = value.get("regions")
    if palette_name and regions:
        raise ValueError("portal: has both palette and regions -- pick one; "
                          "regions supersedes a flat palette, so declaring both is contradictory")
    if not palette_name and not regions:
        raise ValueError("portal: needs either palette (one region) or regions (several)")

    result = {"mask": [int(v) for v in mask], "prompt": prompt}
    if regions:
        if not isinstance(regions, list) or not regions:
            raise ValueError("portal.regions must be a non-empty list")
        loaded = []
        for i, entry in enumerate(regions):
            if not isinstance(entry, dict):
                raise ValueError(f"portal.regions[{i}] must be a mapping with name, mask, palette")
            loaded.append(_load_portal_region(entry, config, where=f"portal.regions[{i}]"))
        result["regions"] = loaded
    else:
        palette_name = str(palette_name)
        result["palette"] = palette_name
        result["palette_hex"] = resolve_palette_entry(config, palette_name)
    return result


def load_portal(project: Path, slug: str, config: dict) -> dict:
    """A frame's ``portal:`` block by slug, without resolving cast/locus/pose.

    render.py's check-time lookup (portal-frames.md P5): a portal frame whose
    base render already passes its check should never have to shell out to
    folk at all. Full cast resolution (``load_scenes``) is only worth its
    subprocess cost once a repair pass is actually needed.
    """
    path = project / "frames" / f"{slug}.md"
    if not path.is_file():
        return {}
    front, _ = parse_md(path)
    return _load_portal(front, config)


def _load_shot(front: dict) -> str:
    """Frame-level shot/framing distance: ``shot: full_body`` (see SHOT_TYPES).

    A known key expands to a standard phrase at compile time (``build_text``);
    anything else folds in verbatim, same as free-text ``camera:`` prose --
    this is a convenience vocabulary, not a closed enum, so no warning for an
    unrecognized value. Unset (``""``) is normal for frames with no pose:
    conditioning and no strong opinion about distance.
    """
    return str(front.get("shot") or "")


def _load_cast(project: Path, front: dict, warnings: list[str] | None = None,
               folk_collection: str | None = None) -> list[dict]:
    """Cast frontmatter for each name the frame declares, with overrides applied.

    A bare name is a local ``cast/<name>.md`` as before. A ``person:<slug>``
    ref resolves from folk; any rendering-only facts live in
    ``cast/<slug>.yaml`` and are overlaid on top.

    Anything the frame asked for that cannot be honoured is appended to
    *warnings* rather than dropped quietly.
    """
    warnings = warnings if warnings is not None else []
    resolved: list[dict] = []
    overrides_all = front.get("cast_overrides") or {}
    checkpoints_all = front.get("cast_checkpoints") or {}
    for name in front.get("cast") or []:
        if str(name).startswith("person:"):
            # Overrides are posture-level and folk hands back one prose
            # description, so there is nothing structured to merge into. Until
            # that is designed, say so: the alternative is a frame that
            # specifies a posture and renders a different one.
            if overrides_all.get(name):
                warnings.append(
                    f"cast_overrides for {name} were ignored — overrides do not apply "
                    "to folk refs; put per-shot direction in the frame body")
            checkpoint = checkpoints_all.get(name)
            resolved.append(_load_folk_figure(project, str(name), folk_collection, checkpoint))
            continue
        path = project / "cast" / f"{name}.md"
        if not path.exists():
            warnings.append(f"cast member {name!r} has no cast/{name}.md — "
                            "the figure is missing from this prompt entirely")
            continue
        cast_front, _ = parse_md(path)
        override = overrides_all.get(name) or {}
        if override:
            # Overrides are posture-level: a frame can move the figure without
            # forking the whole cast file.
            cast_front = {**cast_front, "posture": {**cast_front.get("posture", {}), **override}}
        resolved.append(cast_front)
    return resolved


def _load_folk_figure(project: Path, ref: str, folk_collection: str | None = None,
                       checkpoint: str | None = None) -> dict:
    """A ``person:<slug>`` ref, resolved from folk, overlaid with local facts.

    The folk description is authoritative and folds into the ``figure:`` clause
    verbatim, followed by ``appearance_text`` when folk has one (folk's
    ``## Appearance`` section, landed 2026-08-13 — see folk's
    ``docs/design/appearance.md``; this was the first consumer to read it,
    dream-draft's FAQ said "no field for physical description" because until
    now nothing here read the field that already existed). Empty for a figure
    with no ``## Appearance`` section — unchanged from before this was wired
    up. Rendering-only facts (things folk has no reason to care about) live in
    ``cast/<slug>.yaml`` and ride along as an overlay; only ``negative_hints``
    is read today.

    ``checkpoint``, from a frame's ``cast_checkpoints: {<ref>: "<name>"}``
    frontmatter, selects a named ``## Appearance: <name>`` state instead of
    the base section (folk's appearance-checkpoints.md, landed 2026-08-21) --
    e.g. a character's age-7 state for a chapter-1 frame. Unset is the base
    section alone, same as before this was wired up. An unknown checkpoint
    name is not caught here; folk itself raises (folkref.resolve surfaces
    folk's own error, naming the ref and the checkpoints that do exist).
    """
    data = folkref.resolve(ref, collection=folk_collection, checkpoint=checkpoint)
    _, _, slug = ref.partition(":")
    figure: dict = {
        "__folk__": ref,
        "description": str(data.get("description") or ""),
        "appearance_text": str(data.get("appearance_text") or ""),
    }
    if checkpoint:
        figure["checkpoint"] = checkpoint
    overlay_path = project / "cast" / f"{slug}.yaml"
    if overlay_path.exists():
        overlay = yamlio.load(overlay_path)
        hints = overlay.get("negative_hints")
        if hints:
            figure["negative_hints"] = [str(h) for h in hints]
    return figure


def resolve_seed(config: dict, scene: Scene, offset: int = 0) -> int:
    """Frontmatter ``seed:`` is an absolute lock; otherwise base + index + offset.

    A locked seed ignores the offset, so a variation run leaves pinned frames
    exactly where they were.
    """
    locked = scene.front.get("seed")
    if locked is not None:
        return int(locked)
    return int(config.get("seed", DEFAULT_SEED)) + scene.index + offset


def resolve_dims(config: dict, scene: Scene, base: int = 1024) -> tuple[int, int]:
    """Canvas size for this frame's prompt.

    Precedence: a frame's own ``aspect_ratio:`` (an explicit, per-frame
    choice) wins outright; otherwise a declared ``pose:`` reference wins over
    config.yaml's project default, because ``ControlNetApplyAdvanced``
    resizes the preprocessed skeleton to the canvas *non-uniformly* -- a
    canvas shaped for other frames in the project silently stretches or crops
    the pose (see pose-conditioning.md). This is the second time a project
    default reached a posed frame unmatched (``diagnostic-pose-safe`` on
    2026-08-14, ``diagnostic-pose-pg`` on 2026-08-15) and both times the fix
    was applied to config.yaml by hand afterward -- so the pose reference's
    own pixel aspect ratio now wins automatically instead of relying on the
    project author to notice and hand-match it.
    """
    frame_aspect = scene.front.get("aspect_ratio")
    if frame_aspect:
        return aspect_to_dims(str(frame_aspect), base)

    pose_image = scene.pose.get("image")
    if pose_image:
        local = (scene.path.parent.parent / pose_image).resolve()
        dims = imgsize.pixel_size(local)
        if dims:
            width, height = dims
            return aspect_to_dims(f"{width}:{height}", base)
        scene.warnings.append(
            f"pose: {pose_image} — could not read its pixel dimensions to "
            "auto-match the canvas aspect ratio; falling back to "
            "config.yaml's aspect_ratio, which may stretch the pose")

    aspect = str(config.get("aspect_ratio") or DEFAULT_ASPECT)
    return aspect_to_dims(aspect, base)


def model_overrides(config: dict, model: str) -> dict:
    """Per-model tweaks from ``config.models.overrides.<model>``."""
    if not model:
        return {}
    return ((config.get("models") or {}).get("overrides") or {}).get(model) or {}


def _cast_clauses(scene: Scene) -> list[str]:
    """Each cast member's ``figure: ...`` clause, in cast order.

    Shared by ``build_text`` and ``build_portal_repair_text`` so the character
    description is assembled exactly one way -- the repair pass hand-typing
    this separately, and drifting from the base pass, was the failure this
    replaces (see portal-frames.md).
    """
    clauses: list[str] = []
    for cast_front in scene.cast:
        if "__folk__" in cast_front:
            described = str(cast_front.get("description") or "").strip()
            appearance = str(cast_front.get("appearance_text") or "").strip()
            if appearance:
                described = f"{described} {appearance}" if described else appearance
        else:
            pieces = [str(cast_front.get(group, {}).get(key, "")) for group, key in CAST_FIELDS]
            described = "; ".join(p for p in pieces if p)
        if described:
            clauses.append(f"figure: {described}")
    return clauses


def _negative_text(scene: Scene, overrides: dict) -> str:
    hints: list[str] = []
    for cast_front in scene.cast:
        hints.extend(str(h) for h in cast_front.get("negative_hints") or [])
    extra = [str(n) for n in overrides.get("extra_negatives") or []]
    # dict.fromkeys de-duplicates while preserving order.
    return ", ".join(dict.fromkeys([*hints, *DEFAULT_NEGATIVES, *extra]))


def build_text(config: dict, scene: Scene, model: str = "") -> PromptText:
    """Assemble the engine-facing strings from config + frame + cast.

    The positive prompt is a period-joined chain: an optional per-model style
    prefix, the project aesthetic, the frame's time/camera/lighting, its palette
    bias, each cast figure, and finally the frame's prose.
    """
    overrides = model_overrides(config, model)
    aesthetic = [e["text"] for e in load_aesthetic(config) if e["text"]]

    parts: list[str] = []
    if overrides.get("style_prefix"):
        parts.append(str(overrides["style_prefix"]))
    if aesthetic:
        parts.append(", ".join(aesthetic))

    for field_name in SCENE_FIELDS:
        value = scene.front.get(field_name)
        if value:
            parts.append(str(value))

    if scene.shot:
        parts.append(SHOT_TYPES.get(scene.shot, scene.shot))

    bias = scene.front.get("palette_bias")
    if bias:
        parts.append(f"color palette: {bias}")

    if scene.locus_desc:
        parts.append(f"setting: {scene.locus_desc}")

    parts.extend(_cast_clauses(scene))

    prose = " ".join(
        line.strip()
        for line in scene.body.splitlines()
        if line.strip() and not line.startswith("#")
    )
    if prose:
        parts.append(prose)

    return PromptText(
        style=", ".join(aesthetic),
        # Trailing periods are stripped so the join does not double them up.
        positive=". ".join(p.rstrip(".") for p in parts if p),
        negative=_negative_text(scene, overrides),
    )


def build_motion_text(config: dict, scene: Scene, model: str = "") -> PromptText:
    """The prompt for a video engine when the frame declares ``motion:``.

    The start frame already shows who is there and how it looks, so the long
    scene description only buries the movement. This keeps the first
    ``aesthetic:`` phrase as a short style anchor, followed by the motion text.
    The negative is the same as ``build_text``'s.
    """
    full = build_text(config, scene, model)
    overrides = model_overrides(config, model)
    aesthetic = [e["text"] for e in load_aesthetic(config) if e["text"]]
    parts = [str(overrides.get("style_prefix") or ""), *aesthetic[:1],
             " ".join(str(scene.front["motion"]).split())]
    return PromptText(
        style=full.style,
        positive=". ".join(p.rstrip(".") for p in parts if p),
        negative=full.negative,
    )


def build_portal_repair_text(config: dict, scene: Scene, model: str = "") -> PromptText:
    """The prompt for a portal repair pass: format-only aesthetic + cast + ``portal.prompt``.

    Mirrors ``build_text``'s assembly but swaps the frame's full prose for
    ``portal.prompt`` (the far-side environment only) and drops any aesthetic
    phrase marked ``lighting: true`` -- a lighting condition written for the
    base scene directly fights "a different world," the finding this
    reproduces from the hand-run experiment (portal-frames.md). Cast figures
    are included via the same ``_cast_clauses`` helper ``build_text`` uses, so
    the character is never re-described by hand for this pass.
    """
    if not scene.portal:
        raise ValueError(f"{scene.slug}: no portal: block to build a repair prompt from")

    overrides = model_overrides(config, model)
    format_only = [e["text"] for e in load_aesthetic(config) if e["text"] and not e["lighting"]]

    parts: list[str] = []
    if overrides.get("style_prefix"):
        parts.append(str(overrides["style_prefix"]))
    if format_only:
        parts.append(", ".join(format_only))
    parts.extend(_cast_clauses(scene))
    parts.append(scene.portal["prompt"])

    return PromptText(
        style=", ".join(format_only),
        positive=". ".join(p.rstrip(".") for p in parts if p),
        negative=_negative_text(scene, overrides),
    )
