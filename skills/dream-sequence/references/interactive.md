# Interactive realtime scenes

Read before building a scene that someone plays with while it runs: parameters
on keys, sliders or other inputs, drawn in realtime. For a film that is rendered
and then watched, read `blockout.md` instead. A project can use both.

## Which tool

three.js in a browser is the runtime. Blender is for authoring assets and stays
out of the interactive loop.

- **If the motion can be described with an equation, start in three.js** with
  geometry made in code (scrolling, orbits, waves, reveals).
- **If it would be described by pointing at it, author it in Blender** (a rigged
  character, a sculpted object) and load it as glTF.
- glTF carries meshes, skeletons, shape keys and baked animation. It drops
  drivers, constraints and most procedural materials and geometry nodes, so
  parameters and behavior live in the scene's own text files, not the `.blend`.

## Components

Names for the parts, so projects divide the work the same way. They are a
vocabulary, not a library: nothing shared has been extracted yet.

1. **Assets**: what exists. glTF or generated geometry.
2. **Parameters**: what can change. Name, default, range, step, smoothing, in
   one declarative file that also generates the controls panel.
3. **Behaviors**: how parameters and phase become motion.
4. **Clock**: owns time, rate, pause, reverse.
5. **Inputs**: bindings from keys, sliders, MIDI or audio to parameters.
6. **Renderer**: scene, cameras, materials. Draws the current state only.
7. **Recorder**: logs parameter changes for replay or offline export (also the
   way into a film or a depth-guided video model).

## Method

1. **Find the effect before the architecture.** With a reference video, extract
   frames and state what is actually happening in measurable terms: what stays
   fixed, what moves, at what speed, what changes size. The interesting part is
   often a depth cue that contradicts another one, and it is easy to describe
   wrongly from watching. A contact sheet (`ffmpeg ... tile=4x6`) and a strip of
   frames a few seconds apart, side by side, settle most of it.
2. **Gray-box it in one page.** Primitive shapes, the few parameters that carry
   the feeling, a readout. No framework yet. The person playing with it decides
   whether the feeling is there.
3. **Expose the disagreement as a dial.** If the effect is "X behaves unlike
   reality", make a parameter that runs from the effect to the realistic
   version. It is the fastest way to confirm the diagnosis.
   With a reference, measure its speed and make `rate` 1 match it, so the
   first thing seen is a fair comparison and the keys explore from there.
4. **Go back to the reference for each new feature**, not only at the start.
   "It looks like it's floating" and "add night" were both answered by sampling
   a later part of the same video. Look for how it is done and *in what order*:
   a dusk that drains color, then turns blue, then switches lights on one by one
   is a different thing from a darkening filter.
5. **One feature per round, playable at the end of each.** Feel first, then
   grounding, then lighting, then content, then navigation. The person's
   reaction to each round sets the next.
6. **Let stated long-term goals pick the data model, without building them.**
   "Eventually navigable and procedural" was reason to make zones into modules
   and chunks into seeded functions when content was first added. It was not
   reason to build a generator.
7. **Extract a framework only from what survives**, ideally when a second
   project wants the same part.

## Patterns that worked

- **Endless scrolling world**: a list of zones (one file each), expanded into
  numbered chunks. Chunk N is a pure function of N and a seed, built as it
  approaches and disposed behind.
- **Hiding where things begin and end**: spawn fully behind an occluder, and
  fade the oldest chunk into the sky color before it is removed. Draw chunks
  back to front, each in its own scene with depth cleared between.
- **Time of day**: every material, including custom shaders, passes its color
  through one shared `grade()`. Lights are separate meshes, invisible by day,
  each with its own switch-on point on the dial. Additive glows are larger than
  what casts them and need their own fade-in at spawn.
- **Navigating to a place**: do not fast-forward through what lies between.
  Splice the sequence so the destination is the next chunk to appear, then ease
  the speed up to meet it and back down. Keep the splices, so reverse still
  returns through the same world.
- **Auto versus manual parameters**: when the world drives a parameter, disable
  its slider and keys, show the live value, and keep a URL override so tests
  can still pin it.
- **Ambient life** (a window going dark): schedule it outside the deterministic
  state, cap how many things change at once, and choose only among things that
  are actually visible (on screen and not occluded), or most events go unseen.

- **Music that follows the place**: each zone names a track; the zone you are in,
  or *driving to*, decides what plays, so the music arrives with the drive. Equal
  power crossfade (`sin`), tracks that share a name play through unbroken, a track
  faded out is paused so it resumes where it was. Level the files to one loudness
  (`loudnorm=I=-16`), or a crossfade jumps; cut trailing silence from anything that
  loops. Default to off, and start on a key press: browsers refuse autoplay, and
  `play()` rejects with `NotAllowedError` until there has been a gesture. Keep the
  audio out of git when it is a commercial recording (the collections sync out),
  and put the recipe to remake it in the README.
- **`<audio>` works from `file://`, Web Audio analysis does not.** A
  `MediaElementSource` of a local file is cross-origin and reads as silence, so
  anything audio-reactive (beats, loudness) has to be computed ahead of time into a
  data file, not measured live, if the page is to open by double click.
- **A "how it works" view**: when the effect is a trick of layering, show the
  layers. One key eases an orthographic camera round to the side while the layers
  separate in depth, labels say what each is doing right now, and the normal view
  stays live in an inset (scissor viewport) for comparison. Reuse the same scenes;
  only the camera and each scene's z offset change, and reset them after drawing.
  Pull-back teaches more when the hidden parts are shown: make the occluder
  see-through and extend it to where things wait behind it.

## Rules

- Integrate the rate: `phase += rate * dt`. `phase = rate * t` jumps on every
  rate change.
- Make the picture a function of parameters + phase wherever possible. That
  gives scrubbing, reverse, reproducible screenshots and offline export.
  Simulations are the exception; keep them separate.
- Clamp `dt`, or a backgrounded tab leaps ahead when it returns.
- Let phase and every parameter be set from the URL, and let time be frozen.
  Without that an agent cannot screenshot a given state or compare two.
- Open by double click where possible. ES modules do not load from `file://`;
  a classic script tag with a vendored UMD build does (three 0.160 is the last
  release line that ships `build/three.min.js`). Pin the version, no CDN.
- A script that loads after the render loop starts is not there on the first
  frames. Guard late hooks (`window.Mechanism?.draw`), or one exception silently
  ends a `requestAnimationFrame` loop that reschedules at the bottom.
- `material.opacity` does nothing to a custom `ShaderMaterial`. Give it an
  `alpha` uniform (default 1, so the normal picture does not move).
- Layers that need different projections (flat backdrop, perspective
  foreground) can be separate scenes drawn in order, clearing depth between.

## Checking it

- Screenshot fixed states in headless Chromium and look at them. Then check the
  claim itself: two phases at the dial's two ends, compared.
- When adding a parameter, screenshot a few frozen states first and compare
  them afterwards with the new parameter at its default. `psnr` of `inf` proves
  the approved look did not move.
- In a scene that spawns or recycles objects, test each kind at the instant it
  appears: freeze there, screenshot with the object shown and with it hidden
  (over CDP), and require the two to be identical. Test with every mode on;
  glows that only exist at night reach further than the geometry. A contact
  sheet will not catch this.
- For an endless world, make each chunk a pure function of its index and a seed.
  Check that going out and coming back gives the identical frame, and that the
  renderer's geometry count levels off over several round trips.
- Behavior over time (easing, arrival, event rates) is tested by stepping the
  clock, not by waiting. Split `update(dt)` from drawing, expose it on
  `window.debug` with a flag that stops the live loop, and assert on numbers:
  seconds to arrive, largest change in speed, most events at once over twenty
  simulated minutes. Headless frame rates are meaningless for this.
- A count of zero is not a pass or a failure until the test is known to have
  been in a state where the thing could happen. Load that state from the URL;
  do not inherit it from the earlier steps of a long test.
- After a feature that takes over a parameter or changes the starting state,
  rerun the older checks and re-read their URLs. An auto mode will silently
  override a value a test sets.
- The snap `chromium` can only write inside `$HOME`, **and not into dot
  directories** (`~/.cache`): the screenshot silently is not written. Use a
  folder like `~/<project>-check-XXXX` and remove it when done.
- No "before" shots? The project at HEAD is one: `git archive HEAD <project> | tar -x
  -C <dir>`, then screenshot both and compare. This caught a load-order bug that
  looked fine when opened by hand.
- To test audio and key handling for real, drive headless Chromium over CDP with
  Node's built-in `WebSocket` (no packages): `Input.dispatchKeyEvent` counts as a
  user gesture, so `play()` is allowed, and `--mute-audio` keeps it quiet. Freeze
  the loop (`debug.manual`), step `update(dt)`, then wait a moment for the
  elements' real `currentTime`/`paused`/`volume` before reading them.
- WebGL works headless with `--use-angle=swiftshader --enable-unsafe-swiftshader`.
- Stills do not show that keys work or that motion is smooth. Drive the real
  page (key events) for the first, and say that feel is unjudged until a person
  has played with it.

## Where things live

General method goes here. A scene's reference material, measurements, parameter
values and taste decisions go in its own project, `<collection>/<project>/`.
An interactive project has `README.md`, `state.yaml` and its page; it needs no
`frames/`, prompts or gate until it wants GPU renders.

## Research-first environment projects (a walkable garden, 2026-12-18)

For a realtime environment built on a practice or place (a garden, a monastery, a market),
research before gray-boxing:

- **Catalogue first.** `docs/catalog/*.yaml` entries (id, gloss, what, rules, `affects`
  naming the dials or scene slots, sources, confidence, status). Every object or behaviour
  in the scene should cite an entry; a request the catalogue cannot support is explained,
  not silently dropped.
- **Three layers:** rules (fixed, from the catalogue), place (archetype and seeded layout),
  dials (continuous, moved by buttons, sliders, clock or chat). A mood control is only a
  mapping from words or buttons to dial positions, so chat can be added later as one more
  producer of the same mood vector.
- **Weather is state, not a post effect:** inputs (rain, snow) are targets, `wetness` and
  `snow_cover` are integrated states that darken materials and accumulate, so a scene dries
  and thaws over time.
- **A walked route:** stops plus a constant-speed glide between them, level horizon, no bob,
  weather in world space. Comfort claims are inference until tested in a headset.
- **`state.yaml` `kind: interactive`** and no gate needed until GPU renders are wanted.

## Lessons from a first playable garden (2026-12-18)

- **A shader that fails to compile draws black, silently.** In r160 a `#include <...>` that is not at the
  start of its own line (e.g. after `gl_FragColor = ...;` on the same line) breaks the program; the page
  still loads and objects just go black. Find it with
  `chromium --headless=new --enable-logging=stderr --v=0 --dump-dom <url> 2>&1 | grep -A12 "Shader Error"`.
  Put `console.log` values in the page the same way (grep `CONSOLE`).
- **Headless WebGL screenshots**: add `--use-angle=swiftshader --enable-unsafe-swiftshader --virtual-time-budget=3000`,
  and write under `$HOME` (snap chromium). Wrap those flags in a small `shot.sh out.png "query"` script.
  Render once synchronously at setup so the screenshot has a frame; `freeze=1` stops time, `manual=1` stops the loop.
- **Behaviour test page**: a second html (`tools/selftest.html`) loads the same scripts, steps `debug.update(dt)`
  and prints numbers with `console.log`. It caught that wetness dried in seconds (time constants must be
  chosen on purpose: wets in under a minute, dries over about five).
- **Time of day**: a literal 6h to 18h sun leaves dawn and dusk with no sun at all (black screenshots). Stretch the
  day (about 5.2h to 18.8h) so the sun is low and warm at the ends; add a moon light and raise ambient so night reads.
- **Procedural gravel/lines**: fade ridge amplitude with `fwidth(phase)` (needs derivatives) or distant lines alias;
  fake cheap stone shadows in the ground shader from a uniform array (segment-distance ellipses) instead of shadow maps.
- **Mood tables** are plain JS (`garden/moods.js`), not YAML: `file://` pages cannot fetch YAML. Keep them
  declarative (dial targets plus a clamp table) so chat can write the same shape later.
- **Styles from other projects**: an image-space look (an ink-wash post-process, say) ports to a realtime post-process
  pass; diffusion/video looks cannot run live and work offline from captured frames and depth films.
- Gray-box first, then list the weak spots honestly (plate trees, blurry wall, faceted stones) and let the owner
  react before polishing; record them in the handoff.
