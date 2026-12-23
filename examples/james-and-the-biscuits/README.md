# James and the Biscuits

Film: https://www.youtube.com/watch?v=VHikgNRGPPY

A yellow-striped tabby who lives alone in a tiny New York flat full of books
throws the occasional party, and every guest knows the rule: if you're going
to see James, you'd better be ready to make biscuits.

Underneath, it is about being content with your own company and still loving
a crowd now and then. James is not lonely and not waiting to be rescued. He
has a home that was arranged for him by someone who saw him as his own
person, and he lives in it with dignity and a large appetite. The visit is a
treat on both sides. The feeling to leave behind is the warmth of a good
evening at a friend's place: flour on everyone's sleeves, warm biscuits
shared, and an easy goodbye, because there will be a next time.

It must never become sad. The previous human's absence is a quiet fact in
the room, an empty armchair with a cardigan and reading glasses, and not a grief the story dwells on. It
must also never become a cartoon mascot. James is a real cat in real cat
proportions. He is funny because he is completely serious about his two and
a quarter biscuits, not because he winks at the camera. The flat is cramped
and cozy, not twee or whimsical. The books are a real collector's mess,
stacked sideways and double-shelved, not a fantasy library.

## Story notes (for humans — not read by the renderer)

**Source.** A dream, 2026-12-09. Some of it doesn't have to make sense.

**How James talks.** He doesn't, out loud. In the dream it was an
understanding, almost a mind-meld. His guests simply know what he means. On
the page the text speaks for him. In the pictures he is always just a cat.

**The neighbor.** A human neighbor across the landing makes sure James has
everything he needs and looks in on him. The neighbor is also the one who
holds the line on biscuits: two and a quarter is the most James is *allowed*.
Left to himself he would have them all.

**Backstory (optional, carried visually rather than told).** James's previous
human collected books. He saw that James was his own person, so he arranged
for James to live on in the flat independently after he passed away. He had
the bottom third sawn off every door inside the flat (not the front door),
letting James go from room to room. In the book this can live
entirely in images: the cut doors, the empty armchair with its cardigan and
glasses, and the books themselves. (No portrait: faces in frames render
creepy. Image models have drawn a hole in a door more reliably than a missing bottom
third; the missing third is what the story wants.)

**Beats**, matching the frames:

1. The flat: books everywhere, James asleep on a stack. The empty armchair.
2. The doors: James strolling under a door with its bottom third gone.
3. Alone and content: morning at the window, the city below.
4. Guests arrive at the door with bags of flour and buttermilk.
5. The rule: everyone in the tiny kitchen, making biscuits.
6. The joke: the humans make biscuits in the kitchen, and James makes
   biscuits on a cushion (kneading).
7. Two and a quarter: the neighbor sets down James's plate, measured
   exactly and buttered. James is already eyeing the basket.
8. Together: everyone in the main room, eating the biscuits they made, James
   among them with his own plate.
9. Goodbyes on the landing.
10. Quiet again: James curled up, crumbs and all.

**The biscuits.** Fluffy, flaky, diner-style buttermilk biscuits, not the
Australian kind (cookies). That aside can be a line of the text itself.
They must have butter on them. All of them, including the quarter.

**Draft read-aloud lines** (picture-book text, rough):

- "James did not mind being alone. He liked the quiet, and the quiet liked him."
- "Everyone who knew James knew one important thing: if you are going to see
  James, you had better be ready to make biscuits."
- "Not cookies. *Biscuits.* The tall, fluffy, flaky kind they serve at diners."
- "And while his friends made biscuits in the kitchen, James made biscuits
  too. He was, after all, an expert."
- "Two and a quarter, with butter. For James. That was the most he was
  allowed. (He would have liked all of them.)"

**Open questions**

**Cast** (defined in `cast/`, kept consistent across frames): the guests are
Amara, Mei, Dev and Theo, a mix of backgrounds and ages, all friends of
James; the neighbor is Mrs. Delgado. James is always a single normal-sized
cat with one tail.

**Rendering notes.** Keep the word for the other kind of biscuit out of every
frame and cast file; it belongs in the story text only. Avoid rolling pins,
rounds cut with glasses, and cookbooks, which all read as cookie-baking.

**Sound.** The scripts in `sound/` are the whole recipe: `prompts.py` holds every
prompt, `python3 sound/jobs.py jobs.json` turns them into a job file for
`runner.py` (which queues them on a ComfyUI server, `DREAMS_COMFYUI_URL`), and
`mix.py` lays the chosen takes against the picture. Generated audio and job files
are not kept in the repo.

`mix.py` needs numpy and ffmpeg, and the film from `blockout/render.py`. Making
the sounds needs much more, and the scripts record how it was done on one AMD
machine rather than a portable setup: ComfyUI with the LTX 2.5, ACE-Step and
MiniMax Music models; for the Maya1 voices and the CLAP ranking, Docker with a
ROCm image (`$SOUND_IMAGE`) holding torch, transformers, librosa and soundfile,
and a Hugging Face cache (`$HF_HOME`) already holding the models; for the other
narrators, a TTS and a speech-recognition server (`narrate.py`). After making
Maya1 takes, run `maya_check.py`: it has the speech-recognition server
(`$JAMES_ASR_URL`) transcribe them into `maya1/takes.json`, which `mix.py`
needs to choose takes. The `*.sh`
files expect to sit in one folder with the Python files and `lines.json`.
