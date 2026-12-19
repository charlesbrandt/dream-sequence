"""ComfyUI graphs for the three generators."""

def sfx(prompt, seed, secs, name):
    """LTX-2.5 in audio-only mode: text to sound."""
    frames = int(secs * 24) // 8 * 8 + 1
    return {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": "ltx-2.5-22b-distilled-transformer-bf16.safetensors", "weight_dtype": "fp8_e4m3fn"}},
        "aom": {"class_type": "LTXVAudioOnlyModel", "inputs": {"model": ["unet", 0]}},
        "v": {"class_type": "LTXVAudioOnlyEmptyVideoLatent", "inputs": {}},
        **_ltx(prompt, seed, frames, ["v", 0], ["aom", 0], name,
               "speech, talking, voice, music, distortion"),
    }


def _ltx(prompt, seed, frames, video_latent, model, name, negative):
    return {
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": "gemma4-12b-with-proj-ltx-2.5-bf16.safetensors", "type": "ltxv", "device": "default"}},
        "avae": {"class_type": "VAELoader", "inputs": {"vae_name": "ltx-2.5-audio-vae-bf16.safetensors"}},
        "pos": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["clip", 0]}},
        "neg": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["clip", 0]}},
        "cond": {"class_type": "LTXVConditioning", "inputs": {"positive": ["pos", 0], "negative": ["neg", 0], "frame_rate": 24.0}},
        "a": {"class_type": "LTXVEmptyLatentAudio", "inputs": {"frames_number": frames, "frame_rate": 24, "batch_size": 1, "audio_vae": ["avae", 0]}},
        "cat": {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": video_latent, "audio_latent": ["a", 0]}},
        "guide": {"class_type": "CFGGuider", "inputs": {"model": model, "positive": ["cond", 0], "negative": ["cond", 1], "cfg": 1.0}},
        "samp": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler_ancestral"}},
        "noise": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "sig": {"class_type": "ManualSigmas", "inputs": {"sigmas": "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"}},
        "s": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["noise", 0], "guider": ["guide", 0], "sampler": ["samp", 0], "sigmas": ["sig", 0], "latent_image": ["cat", 0]}},
        "sep": {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["s", 0]}},
        "dec": {"class_type": "LTXVAudioVAEDecode", "inputs": {"samples": ["sep", 1], "audio_vae": ["avae", 0]}},
        "save": {"class_type": "SaveAudio", "inputs": {"audio": ["dec", 0], "filename_prefix": name}},
    }


def watch(video, prompt, seed, frames, name):
    """LTX-2.5 video-to-audio: the film's own frames are held fixed, only sound is sampled."""
    return {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": "ltx-2.5-22b-distilled-transformer-bf16.safetensors", "weight_dtype": "fp8_e4m3fn"}},
        "vvae": {"class_type": "VAELoader", "inputs": {"vae_name": "ltx-2.5-video-vae-bf16.safetensors"}},
        "load": {"class_type": "LoadVideo", "inputs": {"file": video}},
        "parts": {"class_type": "GetVideoComponents", "inputs": {"video": ["load", 0]}},
        "enc": {"class_type": "VAEEncode", "inputs": {"pixels": ["parts", 0], "vae": ["vvae", 0]}},
        "mask": {"class_type": "SolidMask", "inputs": {"value": 0.0, "width": 576, "height": 384}},
        "held": {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["enc", 0], "mask": ["mask", 0]}},
        **_ltx(prompt, seed, frames, ["held", 0], ["unet", 0], name, "speech, talking, music, distortion"),
    }


def ace(tags, seed, secs, bpm, name):
    return {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": "acestep_v1.5_turbo.safetensors", "weight_dtype": "default"}},
        "clip": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "qwen_0.6b_ace15.safetensors", "clip_name2": "qwen_1.7b_ace15.safetensors", "type": "ace"}},
        "vae": {"class_type": "VAELoader", "inputs": {"vae_name": "ace_1.5_vae.safetensors"}},
        "pos": {"class_type": "TextEncodeAceStepAudio1.5", "inputs": {"clip": ["clip", 0], "tags": tags, "lyrics": "[instrumental]", "seed": seed, "bpm": bpm, "duration": float(secs), "timesignature": "3" if "waltz" in tags else "4", "language": "en", "keyscale": "C major", "generate_audio_codes": True, "cfg_scale": 2.0, "temperature": 0.85, "top_p": 0.9, "top_k": 0, "min_p": 0.0}},
        "neg": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["pos", 0]}},
        "lat": {"class_type": "EmptyAceStep1.5LatentAudio", "inputs": {"seconds": float(secs), "batch_size": 1}},
        "shift": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["unet", 0], "shift": 3.0}},
        "s": {"class_type": "KSampler", "inputs": {"model": ["shift", 0], "positive": ["pos", 0], "negative": ["neg", 0], "latent_image": ["lat", 0], "seed": seed, "steps": 8, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "dec": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["s", 0], "vae": ["vae", 0]}},
        "save": {"class_type": "SaveAudio", "inputs": {"audio": ["dec", 0], "filename_prefix": name}},
    }


def mm3(caption, seed, secs, name):
    return {
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": "minimax_music3_text_encoder_pruned_bf16.safetensors", "type": "minimax"}},
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": "minimax_music3_dit_fp16.safetensors", "weight_dtype": "default"}},
        "vae": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_music3_dav.safetensors"}},
        "pos": {"class_type": "MiniMaxMusic3TextEncode", "inputs": {"clip": ["clip", 0], "caption": caption, "lyrics": "", "seed": seed, "max_duration": float(secs), "cfg_scale": 1.7, "top_k": 50}},
        "neg": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["pos", 0]}},
        "lat": {"class_type": "EmptyMiniMaxMusic3LatentAudio", "inputs": {"seconds": ["pos", 1], "batch_size": 1}},
        "s": {"class_type": "KSampler", "inputs": {"model": ["unet", 0], "positive": ["pos", 0], "negative": ["neg", 0], "latent_image": ["lat", 0], "seed": seed, "steps": 30, "cfg": 1.7, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "dec": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["s", 0], "vae": ["vae", 0]}},
        "save": {"class_type": "SaveAudio", "inputs": {"audio": ["dec", 0], "filename_prefix": name}},
    }
