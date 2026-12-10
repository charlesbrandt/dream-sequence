# Watched builds and style references

Status: **idea, 2026-12-12. Nothing here is built.** Written down so a later
session can start from the questions rather than the conversation.

Two separate ideas came out of the first picture book (`examples/james-and-the-biscuits`):

1. rendering only what is being watched, possibly nightly;
2. mixing or pinning visual styles using a reference image.

## 1. Render only what someone is watching

The wish: stories rebuild on a schedule, folding in features of the present
(season, weather, date, something that happened), but only while someone is
reading them. A story nobody opens costs nothing, and can be revived if interest
returns.

What already exists to build on:

- `state.yaml` `status: active | paused | abandoned | done`. `paused` is the
  natural "dormant" state; the text, prompts and ledger all stay in git.
- Re-running `render.py` is safe and cheap; unchanged frames are skipped, and a
  pinned seed makes a re-render a controlled comparison.
- A dashboard that reads the ledgers could see which pages are opened.
- Delegation (`delegation: gate: self`) lets an agent re-gate a project after
  its own text changes, which an unattended build would need. Preflight still
  runs and refuses on memory, queue or a dirty tree.
- The per-project book page (`examples/james-and-the-biscuits/book/build.py`) is a candidate
  "thing being watched".

Open questions, for a human to decide before anyone builds this:

- **What counts as watched?** Page opens in the book viewer, a reaction to a
  Telegram send, an explicit "keep this one going" flag. Opens are cheap to
  measure and easy to inflate by accident; a flag is simple and honest.
- **What is allowed to change?** If the present can rewrite frames, every
  rewrite invalidates the gate, so the build either needs a delegated project
  or a narrow, declared set of variable fields (a `today:` block in a frame, say)
  that does not count as the approved text.
- **Budget and queue.** A cap per night, and never starting when the queue is
  busy or memory is short (preflight covers the second already).
- **Revival.** `paused` plus a short `revive_when` note, and a way to ask for one
  more render on demand.
- **Who is told.** A collection can allow external delivery of renders
  (`policy.deliver_external`); a nightly build should say what it did and why it
  skipped the others.

## 2. Mixing styles and pinning to a reference

What the james renders showed (2026-12-11, same seeds, same text, Flux Krea
against HiDream I1): one model held cast wording, scale and animal counts and
gave bright clean pages; the other gave heavier ink and moodier light, the best
single-subject night frame, but drifted on multi-person scenes. Which models are
current changes quickly; your ComfyUI notes are where the
picks live, so this note does not name a winner.

A mixed book is plausible: pick the model per frame by what the frame needs
(a crowd needs cast fidelity, a lone sleeping cat can take the moodier look).
The book page already switches models for the whole book; per-frame choice is a
small change to its `MODEL_ORDER` handling plus a per-frame pick in
`captions.md`.

Pinning a look to a reference image (use one finished frame as the style for the
others) needs image conditioning that the adapters do not wire for stills.
The reference-image side is specified but unbuilt;
this would be the first consumer. Questions: IP-Adapter or similar on which
models, how strongly before it copies composition instead of style, and where
the reference file lives so it survives across hosts (the ledger travels, the
bytes do not).

A cheap experiment before any code: render one frame with a style phrase lifted
from the reference's own look ("heavy ink line, grey-blue shadows, a single warm
lamp") added to `config.yaml` `aesthetic`, and compare.
