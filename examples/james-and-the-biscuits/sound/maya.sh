#!/bin/sh
# Waits for runner.py to finish, then runs maya.py in a throwaway GPU container.
D=$HOME/overnight-sound-20261214

docker run --rm --name sound-maya1 --device /dev/kfd --device /dev/dri --group-add video --ipc=host \
  -e HSA_OVERRIDE_GFX_VERSION=11.5.1 -e HIP_VISIBLE_DEVICES=0 -e HF_HUB_OFFLINE=1 -e USE_HUB_KERNELS=0 \
  -v $HOME/models/huggingface:/root/.cache/huggingface:ro -v $D:/work -v $HOME/tts-eval:/tts:ro \
  comfyui-comfyui:latest sh -c '/opt/venv/bin/pip install -q --no-deps snac && /opt/venv/bin/python -u /work/maya.py'
