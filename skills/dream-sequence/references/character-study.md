# Character studies and character sheets

How to find a character with someone who doesn't know yet what the character
looks like ("I'll know it when I see it"). First run 2026-12-15; the user said
the process was really helpful. Stages 1-4 below were run that day; stage 5 is
the intended continuation and has **not been run yet**, so revise it when it is.

## The loop

Show pictures first and ask questions second. Every round is a batch of stills
on one reloadable page, built so that a very short answer ("1, 4, 6 and 8",
"I like 5", "face 7, style 2") fully steers the next round.

1. **Spread** (~12 takes). One line of brief in, takes that *disagree on
   purpose*. Pick the axes likely to matter (how human, age, medium, mood,
   register) and vary several at once. Same seed throughout. Don't ask for
   attributes or a style up front.
2. **Combine** (~12 takes). They name the takes with elements they like, usually
   3-4. Render all pairs, the triples, and one or two with everything, and put
   the source numbers in the names (`1+6 ...`), so a winner also says which
   ingredient made it work.
3. **Find the face** (~8 takes). Hold style, costume, framing and seed fixed
   (one prompt template) and vary only the face: age, bone structure, skin,
   eyes, expression. Include "as they are" as the control.
4. **Find the style** (~8 takes). Give the favourite image to an edit model and
   repaint it in different mediums, with "keep the same person, pose, costume
   and composition" in every prompt. Image-to-image, not re-prompting, or the
   composition changes too and the comparison is lost. 3 and 4 are independent
   and can run together.
5. **The sheet** (not run yet). Chosen face in chosen style, then from that
   reference image with an edit model: front / three-quarter / profile / back,
   a row of expressions, full body, key props and costume details, palette.
   Write the description that reproduces them into `cast/<name>.md`.

## Taking the character into 3D

First run overnight 2026-12-15, image to dancing character in one night. Model
and graph details: your ComfyUI notes.

First ask: do they picture the character turning around and moving through a
space, or facing us and coming alive? Turning needs real 3D. Facing us can be
2.5D (the illustration cut into layers and puppeted).

For full 3D:

1. With the edit model, make a full body in an A-pose: empty hands, arms clear
   of the body, no halo or props, plain backdrop. Face reference and costume
   reference can be two separate input images. Do this for several costumes.
2. Convert each with both models and put turntables on the page. About 2 minutes
   each, so people can choose a costume by spinning it. The flat illustration is
   a fine input; a floating bust is not. Side and back views were not needed.
3. Model props and thin parts separately. A halo or drum extracted with the edit
   model may only need to be a flat textured card.
4. Rig in Blender: joint positions read off front and side orthographic renders,
   bones named like MPFB's `game_engine` rig, automatic weights on a decimated
   copy, everything above the chin weighted to the head. Then retarget the motion
   onto those bones and re-pin the feet for the new proportions. Worked first try.
5. An illustrated look in one pass: vertex color times a two-step shadow ramp,
   emission only, plus an inverted-hull ink line. Render transparent and overlay
   on a background painted in the same style for a first look. 16 s took 8 min.
6. If the painted set has foreground elements, cut them into a transparent layer
   and composite it over the character. SAM 3.1 on the render host with text prompts
   (`SAM3_Detect`, `"grass:20"`, `"flower:20"`) got most of it in 26 s; key out flat
   ground between blades and check the cutout on magenta.
7. Frame and finish. With a fixed camera, take the union of the alpha bounds over
   all rendered frames to see how far you can zoom before a hand leaves the frame
   (1.33x here), and check a few stills composited on the set before the full
   render. If the motion came from a video, mux that video's audio back in
   (`-map 0:v:0 -map 1:a:0 -c copy`) and leave `muted` off the page's `<video>`.
   Number each cut (`dance-v1`, `-v2`, ...) and keep the earlier ones on the page.
8. Not solved yet: soft face, fingers, secondary motion (braids, feathers,
   skirt), ground shadow and real depth in the set.

## Working with the person

- **The main interface is a static HTML page they reload.** Set it up before the
  first batch finishes. Newest round on top, earlier rounds kept, numbered
  cards, click to enlarge, prompts folded under each. List planned takes so
  images fill in as they land.
- Look at every batch on a contact sheet (`montage`) before reporting. Say what
  the model actually did, including takes that missed the brief.
- Report briefly: 3-4 favourites with a sentence each, patterns across the
  batch, then 2-4 next moves with examples of a one-line answer.
- The most useful observations were **forks in the character** that the images
  exposed (a mask made her someone serving the goddess; without it she was the
  goddess). Name those when they appear.
- Flag when the model drags in something nobody asked for, such as a real
  culture's regalia, and offer a way to steer. The choice is theirs.
- Their picks outrank yours, including a pick you had flagged.

## Prompting findings (Krea 2 Turbo, 2026-12-15, one seed)

- "<animal> woman" often yields the animal's head, or just the animal,
  especially in decorative styles (art nouveau gave a plain owl with a crown).
  State "a human woman's face, not a bird face".
- "A mask pushed up on her forehead" nearly always renders as an animal-head
  hat. If the mask should read as an object, have them hold it or hang it.
- Shaman + feathers + drum pulls strongly toward Native American imagery. Naming
  other materials is the likely counter (untested).

## Prompting findings (Qwen-Image 2.1 edit, 2026-12-16)

- **To change the view or the medium, describe the result and go easy on
  "keep".** "Same pose, same everything, seen from behind" returned the input
  three times; "the camera is directly behind her, we see the back of her
  braids, the heels of her boots, no face" gave a clean turnaround. Restyles
  behaved the same: "repaint as X, keep ..." barely changed, "A backlit
  cathedral stained glass window. Every shape is a separate piece of glass..."
  worked.
- Two references work well: "the woman is the one in image 2; take the costume
  and drawing style from image 1". Also place + character for scene shots.
- A costume drifts from image to image unless it is given as a reference.

## Running it

A study is a **sketchbook, not a project**: `~/dreams/<collection>/sketches/<character>/`, no `state.yaml`, frames or gate, so
`status.py` ignores it. Prompts, scripts and notes are committed; images, GLBs
and `index.html` are gitignored. Offer to promote it to a project once there is a
character. Keep a `NOTES.md` there with picks so far and what is next. If the
work is meant to be private, ask where it should live first.

Copy `../scripts/character-study/` into the sketch folder:

- `build.py` writes `index.html` from every `round-NN.py` (needs `TAKES`, a list
  of `(slug, prompt)`, plus `SEED` and a docstring). Re-run after adding a round.
- `run_remote.py round-NN` renders a round on the render host. The round file also sets
  `KIND = "krea"` (Krea 2 Turbo, ~1 min per still) or `KIND = "edit"` plus
  `SOURCE = "<path in the folder>"` (Qwen-Image 2.1 edit, ~3 min per still).
  It skips finished images.

If the host is shared, submit through your job queue even for a short batch, since
other work may own it: copy the scripts, round files and any `SOURCE` image to a
folder there, run `python3 <dir>/run_remote.py round-NN` under the queue, and copy the PNGs back in a background loop that ends when the images
are all there or the job has ended. Say up front if the queue will make them wait.

Lessons from running it (2026-12-15):

- Check the queue before each batch. Two rounds went straight to ComfyUI early in
  the evening; later an overnight benchmark owned the host, and direct requests
  would have made its jobs yield and rerun.
- Queue dependent rounds in order in the same group (clean-up, then views made
  from the clean-up). The page can list them all before any has run.
- Type-check a hand-written graph against `/object_info` before queueing it. A
  typo found after an hour in the queue costs the hour.
- Put "what has actually run" in `NOTES.md` separately from what is queued.
