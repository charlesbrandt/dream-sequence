---
title: "Cat sitting or asleep: blink, head turn, tail, breathing"
skeleton: [quadruped]
subject: [cat]
action: [sit, sleep, blink, look, breathe]
aka: [rest, watch, tail-sway, tail-wag, swish, content, curled, nap]
form: procedural
status: used
license: own
where:
  - examples/james-and-the-biscuits/blockout/lib.py
  - examples/james-and-the-biscuits/blockout/shots.py
  - examples/james-and-the-biscuits/blockout/blender/sit.py
---

`cat_sitting` takes head yaw and pitch, eyes, pupil direction and tail sway;
`cat_curled` takes breath. Animated with sine waves and eases in `shots.py`:
watching from a sill (shot 03), looking up at guests (04), asleep (10).

A tail hanging over a ledge (`wrap=False`) takes `wag`, in cycles: a contented
side-to-side swish that lags toward a curled-up tip (shot 03). Keep the path
length near the resting tail's when changing its reach, or the tail grows.

Sitting is a still skinned body (`blender/sit.py`, no skeleton) with a staged
head and tail; the curled cat is solid parts. No transition between standing,
sitting and curled.
