#!/bin/sh
# Runs rank.py in a throwaway CPU container on the render host.
D=$(cd "$(dirname "$0")" && pwd)   # the folder holding the scripts and job files
OUT=${COMFYUI_OUTPUT:-$HOME/repos/comfyui/output}
docker run --rm -e HF_HUB_OFFLINE=1 -v "${HF_HOME:-$HOME/models/huggingface}":/root/.cache/huggingface:ro -v "$D":/work -v "$OUT/sound":/out:ro \
  "${SOUND_IMAGE:-comfyui-comfyui:latest}" /opt/venv/bin/python /work/rank.py /work/prompts.py /out/sfx /work/scores.json /out/music
