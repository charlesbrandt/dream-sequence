"""Model adapters: the one place that knows a specific engine's node graph.

An adapter answers three questions about a model, and nothing else:

* **what graph** does this text turn into (``build``)
* **what is illegal** for this model (``validate`` -- H3's ``17k+5`` length grid
  is a real constraint, not a style preference)
* **what does it cost and produce** (``kind``, ``profile``, ``default_steps``)

Everything downstream is shared: ``frames.py`` assembles the text, ``render.py``
submits, polls, and writes both ledgers. That split is the point -- the previous
system forked a whole ``compile.py`` and ``render_batch.py`` per project, so a
fix to the render loop landed in one project and nowhere else.

Adapters do **not** submit, poll, download, or write to any ledger.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..frames import PromptText


@dataclass
class Spec:
    """Everything an adapter needs to emit a graph for one frame."""

    slug: str
    text: PromptText
    width: int
    height: int
    seed: int
    steps: int
    cfg: float | None = None
    length: int | None = None          # video frame count
    fps: float | None = None
    audio: str = ""                    # engines with native audio fold this in
    # Image references. At compile time these are project-relative paths; the
    # render path uploads them and rewrites the node to ComfyUI's returned name.
    first_frame: str = ""
    last_frame: str = ""
    # A reference photo for ControlNet conditioning -- project-relative, uploaded
    # the same way as first_frame/last_frame. pose_type selects the ControlNet
    # union conditioning category (openpose/depth/canny/...); pose_estimator
    # selects which preprocessor node produces it within that category (see
    # POSE_PREPROCESSORS). An adapter with no pose_controlnet ignores all of
    # this entirely.
    pose_image: str = ""
    pose_type: str = ""
    pose_estimator: str = ""
    pose_weight: float = 0.8            # 1.0 desaturates the render across the
                                         # full denoise range -- see pose-conditioning.md
    pose_resolution: int = 512          # preprocessor's own working resolution,
                                         # not the render canvas -- 768 verified
                                         # better for hand/finger keypoints
    # A portal repair pass (portal-frames.md): the base render to inpaint --
    # project-relative, uploaded the same way as first_frame/last_frame -- and
    # the mask rectangle to re-sample, in that image's own canvas pixels. Only
    # ``build_portal_repair`` consumes these; ``build`` ignores them.
    portal_image: str = ""
    portal_mask: tuple[int, int, int, int] | None = None
    portal_denoise: float = 1.0
    portal_grow_mask_by: int = 6
    extra: dict = field(default_factory=dict)


# type -> estimator -> the preprocessor node that turns a reference photo into
# the image a ControlNet actually conditions on. Both openpose estimators have
# been run end-to-end (see the comfyui-local skill's Flux ControlNet section);
# add an entry here only once an estimator has produced a verified render, not
# from the union model's documented type list -- an untested preprocessor node
# name is a silent bad render waiting to happen.
POSE_PREPROCESSORS = {
    "openpose": {
        "openpose": "OpenposePreprocessor",
        "dwpose": "DWPreprocessor",   # verified 2026-08-14: materially better
                                       # hand/finger keypoint accuracy, ~5s slower
    },
}

# type -> which estimator to use when a frame doesn't say (pose.estimator: "").
# dwpose is the default given the accuracy difference above; openpose remains
# selectable explicitly.
DEFAULT_POSE_ESTIMATOR = {"openpose": "dwpose"}


def pose_preview_workflow(image_name: str, pose_type: str, estimator: str,
                          resolution: int) -> dict:
    """``LoadImage -> <preprocessor> -> SaveImage`` -- nothing else.

    No ``ControlNetApplyAdvanced``, no ``KSampler``, no checkpoint: this is
    the skeleton the reference photo actually produces, visible in seconds
    instead of after a full ~100s render has already followed it. See
    ``pose_preview.py`` and ``pose-conditioning.md``'s ``diagnostic-pose-pg``
    incident (2026-08-15) -- a crop tight enough to have no full body in
    frame produced a handful of disconnected keypoints, and the first
    visible sign of that was the finished render, one full Flux pass later.
    Adapter-independent on purpose: which checkpoint eventually consumes the
    pose has no bearing on whether the pose itself is usable.
    """
    preprocessor = POSE_PREPROCESSORS[pose_type][estimator]
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "2": {"class_type": preprocessor,
              "inputs": {"image": ["1", 0], "resolution": resolution}},
        "3": {"class_type": "SaveImage",
              "inputs": {"images": ["2", 0], "filename_prefix": "pose-preview"}},
    }


class Adapter:
    """Base class. Subclasses set the class attributes and implement ``build``."""

    name: str = ""
    aliases: tuple[str, ...] = ()
    kind: str = "image"                # image | video | audio
    profile: str = ""                  # key in model_profiles.yaml, "" if none
    default_steps: int = 20
    default_cfg: float | None = None
    default_length: int | None = None
    default_fps: float | None = None
    needs_first_frame: bool = False
    file_tag: str = ""                 # filename_prefix tag; defaults to `name`
    # ControlNet model file for this adapter's family, "" if pose conditioning
    # has not been wired (or verified) for it. compile.py checks this before
    # trusting spec.pose_image -- see the honors_negative comment below for why
    # that check lives there and not here.
    pose_controlnet: str = ""
    # Has this exact graph ever completed a render on this machine? Unverified
    # shapes are wired from documented pairings and are worth one cheap test
    # before anything expensive depends on them.
    verified: bool = True
    # Does this graph have a real negative-conditioning input? Flux at cfg 1.0
    # and MiniMax do not, so the negative text `frames.py` assembles from cast
    # `negative_hints` goes nowhere. That is a property of the model, and the
    # compiler warns about it -- an agent should not have to know which engines
    # quietly discard half the prompt. `the-silver-tether` asked to exclude
    # "jewelry, chain" and rendered a chain necklace.
    honors_negative: bool = True
    # Can this adapter build a portal repair pass (portal-frames.md)? Only an
    # adapter with a checkpoint-based (not UNET-only) inpaint-capable graph
    # sets this -- render.py checks it before attempting a repair rather than
    # letting ``build_portal_repair``'s NotImplementedError surface mid-run.
    supports_portal_repair: bool = False

    @property
    def tag(self) -> str:
        return self.file_tag or self.name

    def prefix(self, spec: Spec) -> str:
        """``<slug>.<tag>.s<seed>.n<steps>`` -- the convention every render on
        disk already follows, so old and new outputs sort together."""
        return f"{spec.slug}.{self.tag}.s{spec.seed}.n{spec.steps}"

    def validate(self, spec: Spec) -> list[str]:
        """Reasons this spec cannot be rendered. Empty means go."""
        problems: list[str] = []
        if self.needs_first_frame and not spec.first_frame:
            problems.append(f"{self.name} needs a first frame image (--first-frame)")
        return problems

    def build(self, spec: Spec) -> dict:  # pragma: no cover - abstract
        raise NotImplementedError

    def build_portal_repair(self, spec: Spec) -> dict:  # pragma: no cover - abstract
        """A masked, prompt-scoped re-sample of ``spec.portal_image`` inside
        ``spec.portal_mask``. Only called when ``supports_portal_repair``."""
        raise NotImplementedError(f"{self.name} has no portal-repair pass wired")


def _registry() -> dict[str, Adapter]:
    from . import flux, minimax, wan

    found: dict[str, Adapter] = {}
    for module in (flux, wan, minimax):
        for adapter in module.ADAPTERS:
            for key in (adapter.name, *adapter.aliases):
                found[key] = adapter
    return found


_ADAPTERS: dict[str, Adapter] | None = None


def _all() -> dict[str, Adapter]:
    global _ADAPTERS
    if _ADAPTERS is None:
        _ADAPTERS = _registry()
    return _ADAPTERS


def get(name: str) -> Adapter:
    """Look up an adapter by name or alias. Raises KeyError with the full list."""
    found = _all()
    if name not in found:
        raise KeyError(f"unknown model {name!r}; known: {', '.join(names())}")
    return found[name]


def names() -> list[str]:
    """Canonical adapter names, without aliases."""
    return sorted({a.name for a in _all().values()})


def resolve(name: str) -> str:
    """Canonical name for a name-or-alias."""
    return get(name).name
