---
title: 100STYLE, locomotion in 100 styles
skeleton: [biped]
subject: [human]
action: [walk, run, idle, sidestep]
aka: [library, mocap, gait, style, drunk, old, proud, depressed, elated, tiptoe, march, strut]
direction: [forward, backward, sideways]
phase: [transition]
form: mocap
status: tried
license: CC-BY-4.0 (credit "The 100STYLE Dataset - Ian Mason")
where:
  - motion-library/100style
  - https://www.ianxmason.com/100style/
---

810 BVH clips, 22 hours, 28-bone XSens skeleton at 60 fps: the same walks, runs,
sidesteps and idles performed in 100 characters or moods. The files are unedited
and include T-poses; usable ranges are in `100STYLE/Frame_Cuts.csv`.
Licence read from the author's page and the Zenodo record (8127870), 2026-12-15.

Search the clips with `toolkit/motion_library.py <words> --source 100style`.

Tried 2026-12-27: neutral and angry forward walks on MPFB bodies. Start past the
opening T-pose. The head and neck at zero rotation look down: raise neck 27 and head 21 degrees
(`RAISE` in mpfb_motion.py, retuned 2026-12-31; it was neck 8 and head 17).
