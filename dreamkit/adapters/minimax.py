"""MiniMax H3 (fl2va): first/last frame → video **with native audio**.

Wired from `~/.claude/skills/comfyui/minimax-h3-operator-guide.md`, which is
written to be followed literally. Three of its hard rules are enforced here
rather than left to the operator:

* **no negative prompt exists** -- there is no ``negative`` input anywhere, which
  is why this model uses ``SamplerCustomAdvanced`` and not ``KSampler``. The
  cast's negative hints are silently unused; say what you do not want inside the
  positive prompt instead;
* **``length`` lives on a ``17k+5`` grid**, trained range 124–362;
* **audio is the whole point** -- forget to wire ``VAEDecodeAudio`` into
  ``CreateVideo.audio`` and you get a silent clip after hours of GPU time. The
  wiring is not optional here, and ``Spec.audio`` is folded into the prompt so
  the model is actually told what to generate.

Cost is the reason the gate exists: 864×480×124 measured 48 min 38 s on the render host,
and a full render at 1344×768 runs into hours.
"""

from __future__ import annotations

from . import Adapter, Spec

MAX_WIDTH, MAX_HEIGHT = 1344, 768
MIN_LENGTH, MAX_LENGTH = 124, 362


class MiniMaxH3(Adapter):
    name = "minimax_h3"
    aliases = ("h3", "minimax_h3_fl2va")
    file_tag = "h3"
    kind = "video"
    profile = "minimax_h3"
    default_steps = 20
    default_length = 124          # ~5.2 s at 24 fps -- the Phase 2 test length
    default_fps = 24.0
    needs_first_frame = True
    honors_negative = False   # no negative input exists on H3; see module docstring

    def validate(self, spec: Spec) -> list[str]:
        problems = super().validate(spec)
        length = spec.length or self.default_length
        if (length - 5) % 17:
            problems.append(f"length {length} is not on H3's 17k+5 grid (…, 107, 124, 141, …)")
        if not MIN_LENGTH <= length <= MAX_LENGTH:
            problems.append(f"length {length} is outside H3's trained range {MIN_LENGTH}-{MAX_LENGTH}")
        if spec.width % 32 or spec.height % 32:
            problems.append(f"{spec.width}x{spec.height}: H3 needs both sides a multiple of 32")
        if spec.width > MAX_WIDTH or spec.height > MAX_HEIGHT:
            problems.append(
                f"{spec.width}x{spec.height} exceeds H3's native canvas {MAX_WIDTH}x{MAX_HEIGHT}"
            )
        return problems

    def prompt_text(self, spec: Spec) -> str:
        """H3 takes one string, and it generates the soundtrack from it too."""
        prompt = spec.text.positive
        if spec.audio:
            prompt = f"{prompt}. Audio: {spec.audio.rstrip('.')}"
        return prompt

    def build(self, spec: Spec) -> dict:
        length = spec.length or self.default_length
        workflow = {
            "1": {"class_type": "UNETLoader",
                  "inputs": {"unet_name": "minimax_h3_fl2va_pruned_fp8_scaled.safetensors",
                             "weight_dtype": "default"}},
            "2": {"class_type": "CLIPLoader",
                  "inputs": {"clip_name": "qwen3vl_32b_minimax_h3_bf16.safetensors",
                             "type": "minimax"}},
            "3": {"class_type": "VAELoader",
                  "inputs": {"vae_name": "minimax_h3_video_vae_fp16.safetensors"}},
            "4": {"class_type": "VAELoader",
                  "inputs": {"vae_name": "minimax_h3_audio_vae_fp32.safetensors"}},
            "5": {"class_type": "LoadImage", "inputs": {"image": spec.first_frame}},
        }
        if spec.last_frame:
            workflow["6"] = {"class_type": "LoadImage", "inputs": {"image": spec.last_frame}}

        h3_inputs = {"clip": ["2", 0], "vae": ["3", 0], "prompt": self.prompt_text(spec),
                     "width": spec.width, "height": spec.height, "length": length,
                     "first_frame": ["5", 0]}
        if spec.last_frame:
            h3_inputs["last_frame"] = ["6", 0]

        workflow.update({
            "7": {"class_type": "MiniMaxH3ImageToVideo", "inputs": h3_inputs},
            "8": {"class_type": "BasicGuider",
                  "inputs": {"model": ["1", 0], "conditioning": ["7", 0]}},
            "9": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "res_multistep"}},
            "10": {"class_type": "BasicScheduler",
                   "inputs": {"model": ["1", 0], "scheduler": "simple",
                              "steps": spec.steps, "denoise": 1.0}},
            "11": {"class_type": "RandomNoise", "inputs": {"noise_seed": spec.seed}},
            "12": {"class_type": "SamplerCustomAdvanced",
                   "inputs": {"noise": ["11", 0], "guider": ["8", 0], "sampler": ["9", 0],
                              "sigmas": ["10", 0], "latent_image": ["7", 1]}},
            "13": {"class_type": "VAEDecode",
                   "inputs": {"samples": ["12", 0], "vae": ["3", 0]}},
            # Not optional: without this feeding CreateVideo.audio the render is
            # silent and the GPU hours are wasted.
            "14": {"class_type": "VAEDecodeAudio",
                   "inputs": {"samples": ["12", 0], "vae": ["4", 0]}},
            "15": {"class_type": "CreateVideo",
                   "inputs": {"images": ["13", 0], "fps": spec.fps or self.default_fps,
                              "audio": ["14", 0]}},
            "16": {"class_type": "SaveVideo",
                   "inputs": {"video": ["15", 0], "filename_prefix": self.prefix(spec),
                              "format": "auto", "codec": "auto"}},
        })
        return workflow


ADAPTERS = [MiniMaxH3()]
