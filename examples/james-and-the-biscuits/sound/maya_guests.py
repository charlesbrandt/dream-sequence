#!/usr/bin/env python3
"""The four friends' short lines in Maya1, run on the render host in a throwaway container (see guests.sh).

Writes /work/maya1/<who>-<hello|goodnight>-s<seed>.wav beside the narrators.
"""
import sys
from pathlib import Path

import soundfile as sf
import torch
from snac import SNAC
from transformers import AutoModelForCausalLM, AutoTokenizer

sys.path.insert(0, "/tts")
import maya1_gen as m  # noqa: E402

GUESTS = {
    "amara": "Female voice in her 20s with an American accent. Warm, friendly, bright, a natural everyday greeting.",
    "mei":   "Female voice in her 20s with an American accent. Higher pitch, cheerful, light and quick, easygoing.",
    "dev":   "Male voice in his 30s with an Indian accent. Warm, relaxed, friendly, easygoing.",
    "theo":  "Male voice in his 60s with an American accent. Very low pitch, gravelly, warm, unhurried and fond.",
}
LINES = {
    "amara": {"hello": "Hello, James!",       "goodnight": "Goodnight, James!"},
    "mei":   {"hello": "Hi, James!",          "goodnight": "See you later!"},
    "dev":   {"hello": "Hey there, James!",   "goodnight": "Thanks, James!"},
    "theo":  {"hello": "Good evening, James.",     "goodnight": "Until next time, James."},
}


def main():
    out = Path("/work/maya1")
    out.mkdir(exist_ok=True)
    model = AutoModelForCausalLM.from_pretrained("maya-research/maya1", dtype=torch.bfloat16, device_map="auto", attn_implementation="sdpa")
    tok = AutoTokenizer.from_pretrained("maya-research/maya1")
    snac = SNAC.from_pretrained("hubertsiuzdak/snac_24khz").eval().to("cuda")
    for seed in range(1, 7):
        for who, desc in GUESTS.items():
            for line, text in LINES[who].items():
                path = out / f"{who}-{line}-s{seed}.wav"
                if path.exists():
                    continue
                torch.manual_seed(seed)
                inputs = tok(m.build_prompt(tok, desc, text), return_tensors="pt").to("cuda")
                with torch.inference_mode():
                    ids = model.generate(**inputs, max_new_tokens=700, min_new_tokens=28, temperature=0.4, top_p=0.9,
                                         repetition_penalty=1.1, do_sample=True, eos_token_id=m.CODE_END_TOKEN_ID,
                                         pad_token_id=tok.pad_token_id)
                    levels = m.unpack_snac_from_7(m.extract_snac_codes(ids[0, inputs["input_ids"].shape[1]:].tolist()))
                    if not levels[0]:
                        print(path.name, "no audio", flush=True)
                        continue
                    codes = [torch.tensor(l, dtype=torch.long, device="cuda").unsqueeze(0) for l in levels]
                    audio = snac.decoder(snac.quantizer.from_codes(codes))[0, 0].float().cpu().numpy()
                sf.write(path, audio[2048:] if len(audio) > 2048 else audio, 24000)
                print(path.name, round(len(audio) / 24000, 1), "s", flush=True)


if __name__ == "__main__":
    main()
