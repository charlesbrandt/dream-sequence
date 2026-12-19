#!/bin/sh
# Runs rank.py in a throwaway CPU container on the render host.
D=$HOME/overnight-sound-20261214
docker run --rm -e HF_HUB_OFFLINE=1 -v $HOME/models/huggingface:/root/.cache/huggingface:ro -v $D:/work -v $HOME/repos/comfyui/output/sound:/out:ro \
  comfyui-comfyui:latest /opt/venv/bin/python /work/rank.py /work/prompts.py /out/sfx /work/scores.json /out/music
