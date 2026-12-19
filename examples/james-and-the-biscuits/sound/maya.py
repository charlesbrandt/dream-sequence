#!/usr/bin/env python3
"""Maya1 narrators, run on the render host inside a throwaway container (see maya.sh).

Uses the helpers of ~/tts-eval/maya1_gen.py. Writes /work/maya1/<voice>-<line>-s<seed>.wav.
"""
import json
import re
import sys
from pathlib import Path

import soundfile as sf
import torch
from snac import SNAC
from transformers import AutoModelForCausalLM, AutoTokenizer

sys.path.insert(0, "/tts")
import maya1_gen as m  # noqa: E402

VOICES = {
    "bedtime": "Female voice in her 50s with a British accent. Warm low pitch, gentle bedtime storyteller, unhurried, a smile in the voice.",
    "neighbour": "Male voice in his 60s with an American New York accent. Low, soft, gravelly and kind, telling a story to a child, slow pacing.",
}
# Maya1 performs these tags; placed where the page already smiles.
TAGGED = {"07": "Two and a quarter, with butter. For James. That was the most he was allowed. <chuckle> He would have liked all of them.",
          "07short": "Two and a quarter, with butter. <chuckle> That was the most he was allowed."}


def main():
    spec = json.loads(Path("/work/lines.json").read_text())  # {line id: text}
    out = Path("/work/maya1")
    out.mkdir(exist_ok=True)
    model = AutoModelForCausalLM.from_pretrained("maya-research/maya1", dtype=torch.bfloat16, device_map="auto", attn_implementation="sdpa")
    tok = AutoTokenizer.from_pretrained("maya-research/maya1")
    snac = SNAC.from_pretrained("hubertsiuzdak/snac_24khz").eval().to("cuda")
    for voice, desc in VOICES.items():
        for line, text in spec.items():
            text = TAGGED.get(line, text)
            for seed in (1, 2, 3):
                path = out / f"{voice}-{line}-s{seed}.wav"
                if path.exists():
                    continue
                torch.manual_seed(seed)
                inputs = tok(m.build_prompt(tok, desc, text), return_tensors="pt").to("cuda")
                with torch.inference_mode():
                    ids = model.generate(**inputs, max_new_tokens=2048, min_new_tokens=28, temperature=0.4, top_p=0.9,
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
