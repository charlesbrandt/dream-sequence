---
title: Cat walk driven by distance covered
skeleton: [quadruped]
subject: [cat]
action: [walk]
aka: [stroll, enter, approach, arrive]
form: procedural
status: used
license: own
where:
  - examples/james-and-the-biscuits/blockout/blender/gait.py
  - examples/james-and-the-biscuits/blockout/blender/rig_james.py
  - examples/james-and-the-biscuits/blockout/blender/walkcat.py
  - examples/james-and-the-biscuits/blockout/blender/walk_test.py
---

Skinned, rigged cat walking in a straight line from a standstill to a standstill
(james shot 02). Footfall order, planted paws, heel roll and a held head.

**Reuse:** `gait.py` is plain Python. `DISTANCE`, `STRIDES`, `START`, `END`,
`DUTY` and `LIFT` set the walk; paw slip was 5-9 mm, measured by `walk_test.py`.

**Fixed to the original:** James's proportions, a straight path, no turns or
trot. What made it read as a cat: `skills/dream-sequence/references/blender-rigging.md`.
