#!/bin/sh
cd $HOME/overnight-sound-20261214
while pgrep -f "[w]atch.sh|runner.py watch|[m]aya.sh|sound-maya1" >/dev/null; do sleep 30; done
python3 -u runner.py jobs2.json
