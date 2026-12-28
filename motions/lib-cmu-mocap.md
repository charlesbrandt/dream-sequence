---
title: CMU Motion Capture Database
skeleton: [biped]
subject: [human]
action: [walk, run, dance, sit, jump, climb, wave, skip]
aka: [library, mocap, everyday, gesture, acrobatics, sport]
form: mocap
status: tried
license: free for all uses, including in commercial products; no reselling the data
where:
  - motion-library/cmu
  - http://mocap.cs.cmu.edu/
---

2,548 clips, 9.9 hours, everyday actions, dance, sport, two-person interaction.
Local copy is Bruce Hahne's BVH conversion (frame 0 is an added T-pose), from
https://github.com/una-dinosauria/cmu-mocap; CMU asks that its site not be crawled.
Terms read at mocap.cs.cmu.edu and in the conversion's READMEFIRST.txt, 2026-12-15.

Search the clips with `toolkit/motion_library.py <words>`. Quality varies; CMU says
the higher-numbered subjects tend to be better. Some clips hold one pose for most
of their length (49_09 moves for 5 of 16 s), so look at a clip before picking it
by its description.

Tried 2026-12-15: 05_07 on an MPFB body, beside our own capture, with
a script that maps the bones.
Tried 2026-12-27: 07_01 walk on a child body. `LowerBack` and `Neck` have no length,
so a bone map must aim past them.
