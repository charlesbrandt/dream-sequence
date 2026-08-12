"""Still-image adapters: Flux 1 Dev / Krea, Flux 2 Dev, Z-Image, HiDream.

Encoder and VAE pairings come from your ComfyUI notes' wiring table; where a
model has actually produced renders in this workspace, the graph here reproduces
the one that produced them, byte for byte.

``verified`` marks whether a shape has ever completed a render on this machine.
The unverified ones are wired from the documented pairings rather than from the
old per-project compiler, whose Flux 2 and Z-Image graphs pass a single-encoder
model through ``DualCLIPLoader`` with ``type="flux"`` -- a combination the live
server does not offer, which is consistent with neither model ever having
produced a frame.
"""

from __future__ import annotations

from . import Adapter, Spec, POSE_PREPROCESSORS, DEFAULT_POSE_ESTIMATOR


class _FluxLike(Adapter):
    """Shared shape: CLIPTextEncodeFlux → EmptyLatentImage → ModelSamplingFlux →
    KSampler → VAEDecode → SaveImage. Flux has no negative prompt, so the
    positive conditioning is wired to both KSampler inputs."""

    kind = "image"
    default_steps = 20
    default_cfg = 1.0
    guidance = 3.5
    verified = True
    honors_negative = False   # negative is wired to the positive node; see base class


class Flux1Dev(_FluxLike):
    name = "flux1dev"
    profile = "flux1dev"
    # Verified 2026-08-13: reference photo -> OpenposePreprocessor ->
    # ControlNetApplyAdvanced held a reclined pose across a fully different
    # prompt (setting, wardrobe, lighting). Verified again 2026-08-14 with
    # DWPreprocessor (materially better hand/finger accuracy) and strength
    # 0.8 (1.0 desaturates the render). See the comfyui-local skill's Flux
    # ControlNet section for the raw workflow this reproduces.
    pose_controlnet = "flux1-dev-controlnet-union-pro.safetensors"
    supports_portal_repair = True
    # Verified 2026-08-18 by hand (ten-thousand-doors frame 02, portal-frames.md
    # attempt 4's second try): raising guidance above the base pass's 3.5 helped
    # the masked region commit to the far-side scene instead of drifting back
    # toward the base render's own aesthetic. Not swept -- see the doc's open
    # questions -- but this is the value that actually produced a result.
    portal_repair_guidance = 5.5

    def build(self, spec: Spec) -> dict:
        positive = negative = ["2", 0]
        extra: dict = {}
        if spec.pose_image:
            estimator = spec.pose_estimator or DEFAULT_POSE_ESTIMATOR.get(spec.pose_type, "")
            preprocessor = POSE_PREPROCESSORS[spec.pose_type][estimator]
            extra = {
                "10": {"class_type": "LoadImage", "inputs": {"image": spec.pose_image}},
                "11": {"class_type": preprocessor,
                       "inputs": {"image": ["10", 0], "resolution": spec.pose_resolution}},
                "12": {"class_type": "ControlNetLoader",
                       "inputs": {"control_net_name": self.pose_controlnet}},
                "13": {"class_type": "SetUnionControlNetType",
                       "inputs": {"control_net": ["12", 0], "type": spec.pose_type}},
                "14": {"class_type": "ControlNetApplyAdvanced",
                       "inputs": {"positive": ["2", 0], "negative": ["2", 0],
                                  "control_net": ["13", 0], "image": ["11", 0],
                                  "vae": ["1", 2], "strength": spec.pose_weight,
                                  "start_percent": 0.0, "end_percent": 1.0}},
            }
            positive, negative = ["14", 0], ["14", 1]

        return {
            "1": {"class_type": "CheckpointLoaderSimple",
                  "inputs": {"ckpt_name": "flux1-dev-fp8.safetensors"}},
            "2": {"class_type": "CLIPTextEncodeFlux",
                  "inputs": {"clip": ["1", 1], "clip_l": spec.text.style,
                             "t5xxl": spec.text.positive, "guidance": self.guidance}},
            "3": {"class_type": "EmptyLatentImage",
                  "inputs": {"width": spec.width, "height": spec.height, "batch_size": 1}},
            "4": {"class_type": "ModelSamplingFlux",
                  "inputs": {"model": ["1", 0], "max_shift": 1.15,
                             "base_shift": 0.5, "width": spec.width, "height": spec.height}},
            **extra,
            "5": {"class_type": "KSampler",
                  "inputs": {"model": ["4", 0], "positive": positive,
                             "negative": negative, "latent_image": ["3", 0],
                             "seed": spec.seed, "steps": spec.steps,
                             "cfg": spec.cfg or self.default_cfg,
                             "sampler_name": "euler", "scheduler": "simple",
                             "denoise": 1.0}},
            "6": {"class_type": "VAEDecode",
                  "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
            "7": {"class_type": "SaveImage",
                  "inputs": {"images": ["6", 0], "filename_prefix": self.prefix(spec)}},
        }

    def build_portal_repair(self, spec: Spec) -> dict:
        """Mask the doorway (or window, or mirror), re-sample only that region.

        ``VAEEncodeForInpaint`` + a masked ``KSampler`` at ``denoise 1.0``,
        reusing the same checkpoint/VAE nodes as ``build``. The mask is built
        from two ``SolidMask`` nodes and a ``MaskComposite`` rather than an
        uploaded mask image, since ``portal.mask`` is already a declared
        rectangle -- there is nothing to upload. See portal-frames.md P3.
        """
        x0, y0, x1, y1 = spec.portal_mask
        return {
            "1": {"class_type": "CheckpointLoaderSimple",
                  "inputs": {"ckpt_name": "flux1-dev-fp8.safetensors"}},
            "2": {"class_type": "CLIPTextEncodeFlux",
                  "inputs": {"clip": ["1", 1], "clip_l": spec.text.style,
                             "t5xxl": spec.text.positive,
                             "guidance": self.portal_repair_guidance}},
            "3": {"class_type": "LoadImage", "inputs": {"image": spec.portal_image}},
            "4": {"class_type": "SolidMask",
                  "inputs": {"value": 0.0, "width": spec.width, "height": spec.height}},
            "5": {"class_type": "SolidMask",
                  "inputs": {"value": 1.0, "width": x1 - x0, "height": y1 - y0}},
            "6": {"class_type": "MaskComposite",
                  "inputs": {"destination": ["4", 0], "source": ["5", 0],
                             "x": x0, "y": y0, "operation": "add"}},
            "7": {"class_type": "VAEEncodeForInpaint",
                  "inputs": {"pixels": ["3", 0], "vae": ["1", 2], "mask": ["6", 0],
                             "grow_mask_by": spec.portal_grow_mask_by}},
            "8": {"class_type": "ModelSamplingFlux",
                  "inputs": {"model": ["1", 0], "max_shift": 1.15,
                             "base_shift": 0.5, "width": spec.width, "height": spec.height}},
            "9": {"class_type": "KSampler",
                  "inputs": {"model": ["8", 0], "positive": ["2", 0], "negative": ["2", 0],
                             "latent_image": ["7", 0], "seed": spec.seed, "steps": spec.steps,
                             "cfg": spec.cfg or self.default_cfg,
                             "sampler_name": "euler", "scheduler": "simple",
                             "denoise": spec.portal_denoise}},
            "10": {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["1", 2]}},
            "11": {"class_type": "SaveImage",
                   "inputs": {"images": ["10", 0],
                              "filename_prefix": f"{self.prefix(spec)}.portal-repair"}},
        }


class _UnetFlux(_FluxLike):
    """UNET-only Flux variants: loader, encoder, and VAE are separate files."""

    unet: str = ""
    weight_dtype: str = "default"
    vae: str = "ae.safetensors"

    def _clip_node(self) -> dict:  # pragma: no cover - abstract
        raise NotImplementedError

    def _encode_node(self, spec: Spec) -> dict:
        return {"class_type": "CLIPTextEncodeFlux",
                "inputs": {"clip": ["2", 0], "clip_l": spec.text.style,
                           "t5xxl": spec.text.positive, "guidance": self.guidance}}

    def build(self, spec: Spec) -> dict:
        return {
            "1": {"class_type": "UNETLoader",
                  "inputs": {"unet_name": self.unet, "weight_dtype": self.weight_dtype}},
            "2": self._clip_node(),
            "3": {"class_type": "VAELoader", "inputs": {"vae_name": self.vae}},
            "4": self._encode_node(spec),
            "5": {"class_type": "EmptyLatentImage",
                  "inputs": {"width": spec.width, "height": spec.height, "batch_size": 1}},
            "6": {"class_type": "ModelSamplingFlux",
                  "inputs": {"model": ["1", 0], "max_shift": 1.15,
                             "base_shift": 0.5, "width": spec.width, "height": spec.height}},
            "7": {"class_type": "KSampler",
                  "inputs": {"model": ["6", 0], "positive": ["4", 0],
                             "negative": ["4", 0], "latent_image": ["5", 0],
                             "seed": spec.seed, "steps": spec.steps,
                             "cfg": spec.cfg or self.default_cfg,
                             "sampler_name": "euler", "scheduler": "simple",
                             "denoise": 1.0}},
            "8": {"class_type": "VAEDecode",
                  "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
            "9": {"class_type": "SaveImage",
                  "inputs": {"images": ["8", 0], "filename_prefix": self.prefix(spec)}},
        }


class Flux1Krea(_UnetFlux):
    """Krea's RLHF fine-tune of Flux 1 Dev -- the workhorse for variant runs."""

    name = "flux1krea"
    profile = "flux1krea"
    unet = "flux1-krea-dev_fp8_scaled.safetensors"
    weight_dtype = "fp8_e4m3fn"

    def _clip_node(self) -> dict:
        return {"class_type": "DualCLIPLoader",
                "inputs": {"clip_name1": "clip_l.safetensors",
                           "clip_name2": "t5xxl_fp8_e4m3fn_scaled.safetensors",
                           "type": "flux"}}


class Flux2Dev(_UnetFlux):
    """Flux 2 Dev: one Mistral-based encoder, its own VAE, clip type ``flux2``."""

    name = "flux2dev"
    profile = "flux2dev"
    unet = "flux2_dev_fp8mixed.safetensors"
    vae = "flux2-vae.safetensors"
    verified = False

    def _clip_node(self) -> dict:
        return {"class_type": "CLIPLoader",
                "inputs": {"clip_name": "mistral_3_small_flux2_bf16.safetensors",
                           "type": "flux2"}}

    def _encode_node(self, spec: Spec) -> dict:
        # Single encoder -- there is no clip_l/t5xxl split to fill.
        return {"class_type": "CLIPTextEncode",
                "inputs": {"clip": ["2", 0], "text": spec.text.positive}}


class ZImage(_UnetFlux):
    """Comfy Org's 6B distilled model, Qwen3-4B encoder."""

    name = "zimage"
    profile = "zimage"
    unet = "z_image_bf16.safetensors"
    verified = False

    def _clip_node(self) -> dict:
        return {"class_type": "CLIPLoader",
                "inputs": {"clip_name": "qwen_3_4b.safetensors", "type": "qwen_image"}}

    def _encode_node(self, spec: Spec) -> dict:
        return {"class_type": "CLIPTextEncode",
                "inputs": {"clip": ["2", 0], "text": spec.text.positive}}


class HiDream(Adapter):
    """Four encoders through QuadrupleCLIPLoader, and a real negative prompt."""

    name = "hidream"
    profile = "hidream"
    kind = "image"
    default_steps = 28
    default_cfg = 5.0
    verified = True

    def build(self, spec: Spec) -> dict:
        return {
            "1": {"class_type": "UNETLoader",
                  "inputs": {"unet_name": "hidream_i1_full_fp8.safetensors",
                             "weight_dtype": "fp8_e4m3fn"}},
            "2": {"class_type": "QuadrupleCLIPLoader",
                  "inputs": {"clip_name1": "clip_l_hidream.safetensors",
                             "clip_name2": "clip_g_hidream.safetensors",
                             "clip_name3": "t5xxl_fp8_e4m3fn_scaled.safetensors",
                             "clip_name4": "llama_3.1_8b_instruct_fp8_scaled.safetensors",
                             "type": "hidream"}},
            "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
            "4": {"class_type": "CLIPTextEncodeHiDream",
                  "inputs": {"clip": ["2", 0], "clip_l": spec.text.style,
                             "clip_g": spec.text.style, "t5xxl": spec.text.positive,
                             "llama": spec.text.positive}},
            "4b": {"class_type": "CLIPTextEncodeHiDream",
                   "inputs": {"clip": ["2", 0], "clip_l": spec.text.negative,
                              "clip_g": spec.text.negative, "t5xxl": spec.text.negative,
                              "llama": spec.text.negative}},
            "5": {"class_type": "EmptyLatentImage",
                  "inputs": {"width": spec.width, "height": spec.height, "batch_size": 1}},
            "6": {"class_type": "KSampler",
                  "inputs": {"model": ["1", 0], "positive": ["4", 0],
                             "negative": ["4b", 0], "latent_image": ["5", 0],
                             "seed": spec.seed, "steps": spec.steps,
                             "cfg": spec.cfg or self.default_cfg,
                             "sampler_name": "uni_pc", "scheduler": "simple",
                             "denoise": 1.0}},
            "7": {"class_type": "VAEDecode",
                  "inputs": {"samples": ["6", 0], "vae": ["3", 0]}},
            "8": {"class_type": "SaveImage",
                  "inputs": {"images": ["7", 0], "filename_prefix": self.prefix(spec)}},
        }


ADAPTERS = [Flux1Dev(), Flux1Krea(), Flux2Dev(), ZImage(), HiDream()]
