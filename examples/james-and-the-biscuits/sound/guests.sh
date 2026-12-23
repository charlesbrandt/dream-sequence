#!/bin/sh
# Runs maya_guests.py after the other overnight jobs, so the card is never shared.
while pgrep -f "[m]aya.sh|[r]ound2.sh|[r]ound3.sh|sound-maya1|runner.py jobs" >/dev/null; do sleep 30; done
D=$(cd "$(dirname "$0")" && pwd)   # the folder holding the scripts and job files
docker run --rm --name sound-maya1-guests --device /dev/kfd --device /dev/dri --group-add video --ipc=host \
  -e HSA_OVERRIDE_GFX_VERSION=11.5.1 -e HIP_VISIBLE_DEVICES=0 -e HF_HUB_OFFLINE=1 -e USE_HUB_KERNELS=0 \
  -v "${HF_HOME:-$HOME/models/huggingface}":/root/.cache/huggingface:ro -v "$D":/work \
  "${SOUND_IMAGE:-comfyui-comfyui:latest}" sh -c '/opt/venv/bin/pip install -q --no-deps snac && /opt/venv/bin/python -u /work/maya_guests.py'
