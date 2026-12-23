# How James and the Biscuits was made

A 75-second, wordless film about a tabby, a tiny flat and two and a quarter
biscuits. It is the toolkit's worked example because almost everything in it is
text and code, so it shows the whole workflow and runs on an ordinary computer.

Film: https://www.youtube.com/watch?v=VHikgNRGPPY
The repo holds what rebuilds it;
the picture and sound files are cache and are not in git.

## The path

1. **Concept** (`README.md`). A dream, written down as a logline, a mood and
   three things it must never become: sad, a cartoon mascot, or twee.
2. **Look** (`config.yaml`). Pen-and-watercolour picture book, a five-colour
   palette, a 3:2 spread, and an audio bed. Frames inherit all of it.
3. **Frames** (`frames/`). Ten shots, each a short prose scene with frontmatter
   for what differs from the config. **Cast** (`cast/`) describes James and five
   people once, so every frame says the same thing about them.
4. **One flat** (`blockout/flat.py`, `sets.py`). All ten shots happen in the
   same built apartment, with the layout in metres. Walk through it and every
   shot agrees with every other.
5. **Blockout** (`blockout/`). Props are one-line text definitions that Blender
   turns into meshes (`assets/*.shapes`). James is a skinned, rigged cat built
   and animated in Blender (`blender/`). Shots are staged by hand in
   `shots.py`: positions, motion, cameras and lights, one function per frame.
6. **Overlap check** (`collide.py`). Positions are typed by hand and stills hide
   what passes through what, so a script tests the real meshes on every frame.
   The first film had 96 overlaps nobody had seen.
7. **Picture** (`blockout/render/`, `render.py`). A small dependency-free Rust
   rasterizer draws depth, line and colour passes, then Python finishes them as
   ink and watercolour. No video model and no GPU.
8. **Sound** (`sound/`). Timings come from the animation code, not by ear, and
   a shot `ORDER` list keeps a reordered film and its sound in step. Music, sound
   effects and the one spoken word were generated with hosted or local
   models; the scripts here queue the jobs, rank the takes and mix them. The
   audio itself is not shipped.
9. **Review** (`book/`). A static page puts each picture beside its page text,
   so the person judging reads picture against words.

## What to take from it

- Text first: the concept, look, frames and cast were settled before any 3D.
- Keep modelling, staging and drawing separate, so any one can be replaced.
  The shapes started in a third-party tool and moved to Blender without
  touching the film.
- Check by machine whatever the eye misses.
- The generative models were used only for sound. A film like this needs no
  GPU; one that wants a painted look from a diffusion model can add keyframes
  and a depth-controlled video pass (see the toolkit's blockout notes).

## Rebuild it

Needs Python with numpy and Pillow, Cargo, ffmpeg and Blender 5.3. See
`blockout/README.md`.
