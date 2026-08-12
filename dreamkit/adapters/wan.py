"""WAN 2.2 video adapters.

The two WAN models share a name and not a latent format, which is the single
easiest thing to get wrong here:

| model            | latent node                | VAE               | channels |
|------------------|----------------------------|-------------------|----------|
| ti2v 5B          | ``Wan22ImageToVideoLatent``| ``wan2.2_vae``    | 48       |
| i2v 14B          | ``WanImageToVideo``        | ``wan_2.1_vae``   | 16       |

Crossing them fails at KSampler with ``tensor a (48) must match tensor b (16)``.
The per-project compiler this replaces built the 14B model with the 48-channel
node and VAE, and the 14B model has never produced a frame in this workspace --
the one WAN video in the manifest came from the hosted t2v API, not from here.
"""

from __future__ import annotations

from . import Adapter, Spec


class _Wan(Adapter):
    kind = "video"
    default_steps = 20
    default_cfg = 1.0
    default_length = 81
    default_fps = 24.0
    shift = 8.0

    def validate(self, spec: Spec) -> list[str]:
        problems = super().validate(spec)
        length = spec.length or self.default_length
        if spec.width % 16 or spec.height % 16:
            problems.append(f"{spec.width}x{spec.height}: WAN needs both sides a multiple of 16")
        if length % 4 != 1:
            problems.append(f"length {length} is not on WAN's 4k+1 grid (…, 49, 81, 121)")
        return problems

    def _head(self, spec: Spec, unet: str, vae: str) -> dict:
        return {
            "1": {"class_type": "UNETLoader",
                  "inputs": {"unet_name": unet, "weight_dtype": "default"}},
            "2": {"class_type": "CLIPLoader",
                  "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                             "type": "wan"}},
            "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
            "4": {"class_type": "ModelSamplingSD3",
                  "inputs": {"model": ["1", 0], "shift": self.shift}},
            "5": {"class_type": "CLIPTextEncode",
                  "inputs": {"text": spec.text.positive, "clip": ["2", 0]}},
            "6": {"class_type": "CLIPTextEncode",
                  "inputs": {"text": spec.text.negative, "clip": ["2", 0]}},
        }

    def _tail(self, spec: Spec, workflow: dict) -> dict:
        workflow["9"] = {"class_type": "VAEDecode",
                         "inputs": {"samples": ["8", 0], "vae": ["3", 0]}}
        workflow["10"] = {"class_type": "CreateVideo",
                          "inputs": {"images": ["9", 0],
                                     "fps": spec.fps or self.default_fps}}
        workflow["11"] = {"class_type": "SaveVideo",
                          "inputs": {"video": ["10", 0], "filename_prefix": self.prefix(spec),
                                     "format": "mp4", "codec": "h264"}}
        return workflow


class Wan22Ti2v5B(_Wan):
    """5B hybrid. Text-to-video by default; give it a first frame for i2v."""

    name = "wan22_ti2v_5b"
    aliases = ("wan22_ti2v", "wan22_5b")
    file_tag = "wan22-ti2v"
    profile = "wan22_ti2v_5b"

    def build(self, spec: Spec) -> dict:
        workflow = self._head(spec, "wan2.2_ti2v_5B_fp16.safetensors", "wan2.2_vae.safetensors")
        latent = {"vae": ["3", 0], "width": spec.width, "height": spec.height,
                  "length": spec.length or self.default_length, "batch_size": 1}
        if spec.first_frame:
            workflow["img"] = {"class_type": "LoadImage",
                               "inputs": {"image": spec.first_frame}}
            latent["start_image"] = ["img", 0]
        workflow["7"] = {"class_type": "Wan22ImageToVideoLatent", "inputs": latent}
        workflow["8"] = {"class_type": "KSampler",
                         "inputs": {"model": ["4", 0], "positive": ["5", 0],
                                    "negative": ["6", 0], "latent_image": ["7", 0],
                                    "seed": spec.seed, "steps": spec.steps,
                                    "cfg": spec.cfg or self.default_cfg,
                                    "sampler_name": "uni_pc", "scheduler": "simple",
                                    "denoise": 1.0}}
        return self._tail(spec, workflow)


class Wan22I2v14B(_Wan):
    """14B image-to-video. ``WanImageToVideo`` bakes the start frame into the
    conditioning, so KSampler takes all three of its outputs."""

    name = "wan22_i2v_14b"
    aliases = ("wan22_i2v", "wan22_14b")
    file_tag = "wan22"
    profile = "wan22_i2v_14b"
    needs_first_frame = True

    def build(self, spec: Spec) -> dict:
        workflow = self._head(
            spec, "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors", "wan_2.1_vae.safetensors"
        )
        workflow["img"] = {"class_type": "LoadImage", "inputs": {"image": spec.first_frame}}
        workflow["7"] = {"class_type": "WanImageToVideo",
                         "inputs": {"positive": ["5", 0], "negative": ["6", 0],
                                    "vae": ["3", 0], "start_image": ["img", 0],
                                    "width": spec.width, "height": spec.height,
                                    "length": spec.length or self.default_length,
                                    "batch_size": 1}}
        workflow["8"] = {"class_type": "KSampler",
                         "inputs": {"model": ["4", 0],
                                    "positive": ["7", 0],   # conditioning, image baked in
                                    "negative": ["7", 1],
                                    "latent_image": ["7", 2],
                                    "seed": spec.seed, "steps": spec.steps,
                                    "cfg": spec.cfg or self.default_cfg,
                                    "sampler_name": "uni_pc", "scheduler": "simple",
                                    "denoise": 1.0}}
        return self._tail(spec, workflow)


ADAPTERS = [Wan22Ti2v5B(), Wan22I2v14B()]
