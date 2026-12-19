# YouTube description (public cut) — draft

Title options:
- James and the Biscuits (a 75-second cat story)
- James and the Biscuits: a tabby, a tiny New York flat, and two and a quarter biscuits

---

James is a yellow-striped tabby who lives alone in a tiny New York flat, in
among a great many books. He doesn't mind the quiet. But now and then friends
come up the stairs, and everyone who knows James knows the rule: if you are
going to visit, you had better be ready to make biscuits.

Not cookies. Biscuits. The tall, fluffy, flaky kind they serve at diners.

A short, wordless picture-book film about being content with your own company
and still loving a crowd now and then. Music and sound effects only, no
narration. Headphones are nice.

Made as a 3D storyboard: the flat, the cat and the friends are built and
animated from code, then drawn in a pen-and-watercolour style by our own
renderer. No video-generation model was used for the pictures.

Everything on screen was made with open-source tools: Blender builds the shapes
and rigs and animates the cat; Python, NumPy and a small Rust rasteriser draw
the frames; ffmpeg assembles the film. The story, the shots and the whole
pipeline are plain text in git, and the full project is open (Apache-2.0) so you
can rebuild this film or make your own:
https://github.com/charlesbrandt/dream-sequence
(this film is in examples/james-and-the-biscuits)

The page text for each shot (a read-along picture book) is in the first comment.

Sound: sound effects and music generated with AI tools (music: MiniMax Music 3),
laid on the film by script. One spoken word from a friend at each end, the only
voice in the film.

#cat #shortfilm #animation #3d #picturebook #newyork #biscuits

---

To check before posting:
- The voice model for the guest's "hello" / "goodnight" lines, and the sfx model, if you want them named.
- The GitHub link only works once the repo is pushed; check it before posting.
- Whether to mention AI-generated sound at all in the public text (YouTube's altered/synthetic content disclosure is a separate checkbox in upload).
- Title and hashtags are guesses.
