# dream-sequence

[![James and the Biscuits, a 75-second film made with this toolkit. Click to watch on YouTube.](docs/images/james-and-the-biscuits.jpg)](https://www.youtube.com/watch?v=VHikgNRGPPY)

*James and the Biscuits*, a 75-second film built from code with this toolkit
(click to watch). Its whole project is in `examples/`.

Narrative assets treated like code: every creative decision lives in git as
plain text, and rendered pictures, video and sound are cache. This repo is the
toolkit (status, compile, render, gates, motions) plus two agent skills,
`dream-draft` for writing and `dream-sequence` for operating, under
`skills/`. Licensed Apache-2.0. Its history is a curated set of milestone
commits, not the original development log.

**No GPU needed to start.** Drafting, compiling and 3D blockout films run on an
ordinary computer; see `docs/design/no-gpu-operation.md`. Try the worked
example, a 75-second film built from code:

```bash
./status.py --root . --no-comfyui
less examples/james-and-the-biscuits/docs/how-it-was-made.md
```

The rest of this file calls the workspace `~/dreams/`; any directory works.
**This repo contains no project content** besides that example — collections of
your own are separate repos.

## Workspace layout

`~/dreams/` is a plain directory, not a repo. Each collection is its own git
repo, and this toolkit is another:

```
~/dreams/
├── toolkit/      ← this repo
├── open/         ← collection repo (visibility: open) — toolkit reference examples only
├── personal/     ← collection repo (visibility: open) — the default home for new work
└── private/      ← collection repo (visibility: private) — kept out of common memory; render host + git server only
```

A collection must be a **direct child** of the root, and a project a direct
child of its collection. Discovery looks exactly one level down at each step, so
nesting (`personal/books/<project>`) is invisible to every tool. Group by a
field, not a folder: each `personal` project records `origin: original` or
`origin: adaptation` in its `config.yaml`. Prefer one catch-all collection to a
repo per idea.

### Adding a collection

1. Create the bare repo on the git server: `git init --bare -b main <path-to-your-git-server>/dreams-<name>.git`.
2. Locally: `mkdir ~/dreams/<name>`, `git init -b main`, copy `.gitignore` and
   `.gitattributes` from an existing collection (the `*.jsonl merge=union` line
   is not optional), write `COLLECTION.yaml`, commit, add the remote,
   push.
3. Clone it on the render host under `~/dreams/`. `sync.py` picks it up on its
   next run with no further setup. Check with `sync.py --dry-run`.

### Moving a project between collections

Collections are separate repos, so a move is a copy plus a commit on each side.
History stays in the source repo; say so in the commit message. Three things do
not travel:

- **The gate.** `approved_commit` names a commit in the old repo, so the gate
  reads `BROKEN` afterwards. That is correct: re-approve it in the new home.
  The destination's `policy.gate` may also differ.
- **Render binaries.** `renders/` is gitignored. Copy it by hand on every host
  that has files, or the manifest claims renders the new path does not have.
- **`jobs.jsonl` history.** It belongs to the collection and stays behind.

Set `DREAMS_ROOT` to use a different root.

## Start every session here

```bash
~/dreams/toolkit/status.py
```

It reports, per collection: sync health, and per project the phase, gate state,
frame count, render progress, and any running job. It only reads.

```bash
./status.py                       # open collections only (fails closed)
./status.py --collection private  # opt in explicitly
./status.py --all                 # every collection cloned here
./status.py --ready final         # only projects cleared for a full render
./status.py --json                # machine-readable
./status.py --no-comfyui          # skip the live queue check
```

## Your render server

Nothing about your machines is stored in this repo. Point the tools at a ComfyUI
server in `~/.config/dreams/config.yaml` (or `$DREAMS_CONFIG`):

```yaml
comfyui_url: http://gpu-box.local:8188   # default: http://127.0.0.1:8188
ssh_host: gpu-box                        # optional: size-check model files over ssh
models_dir: ~/ComfyUI/models             # used with ssh_host
```

Each key can also be set with `DREAMS_COMFYUI_URL`, `DREAMS_SSH_HOST` or
`DREAMS_MODELS_DIR`; command-line flags override both.

`--ready <phase>` is the one to check before launching a long job.

## Optional: folk

[folk](https://github.com/charlesbrandt/folk) is a separate people-memory tool.
If it is installed, a frame's cast can name `person:<slug>` instead of a local
`cast/` file, the figure's description comes from folk, and folk decides how much
an agent may decide for a real person (`delegation:` in `state.yaml`, capped per
entity). Fictional casts, like the example's, need none of it; skip this section
unless real people appear in your projects. Design: `docs/design/folk-integration.md`.

## Interactive scenes

Realtime scenes with controllable parameters (three.js, with Blender only for
authoring assets) are a second kind of project beside rendered pieces. The
general method is in `skills/dream-sequence/references/interactive.md`; anything
specific to one scene belongs in that scene's project folder.

## Motions

```bash
./motions.py knead                             # before inventing a movement
./motions.py --skeleton quadruped --action walk
./motion_library.py wave                       # local mocap clips, if this host has them
./motion_library.py tired walk                 # both tools read the same axes
./motion_library.py walk --manner drunk --direction backward
./motion_classify.py clip.bvh                  # propose axes for a new capture
```

One card per movement or motion library: where it lives, how to reuse it, its
licence. General cards (libraries, reusable movements) are in `motions/`;
movements built for one project sit in that project's own `motions/` folder, and
a search reads both. No reference material is stored. Adding a card:
[`skills/dream-sequence/references/motions.md`](skills/dream-sequence/references/motions.md).

## Before a long job

The commands in this section and the next two use the bundled example. Drop
`--root .` and name your own project to run them on your workspace.

```bash
./preflight.py james-and-the-biscuits --root . --phase final --model minimax_h3
```

It exits non-zero and refuses when anything is wrong. For a project that is
ready apart from its gate:

```
preflight: open/my-project → final (MiniMax H3 (fl2va, fp8_scaled))

  FAIL  gate          not gated — nothing approves final
  PASS  working tree  clean and pushed
  PASS  comfyui       0.31.1 (needs 0.30.0+)
  PASS  queue         idle
  PASS  memory        128.1 GB free — needs ~108 GB
  PASS  model files   4/4 present at full size

REFUSED — 1 check(s) failed.
```

The memory check matters because a large model that does not fit can take the
whole machine down, not only the job. The model-file check verifies bytes on
disk (over ssh, when `ssh_host` is set), because a half-downloaded file still
appears in `/object_info`.

Requirements live in [`model_profiles.yaml`](model_profiles.yaml). The
`requires_gb` figures are estimates; raise one after an OOM rather than
rediscovering the same OOM.

## Compiling prompts

`compile.py` turns frames + config + cast into `prompts/<slug>.<model>.comfy.json`
— one file per frame per engine, and the literal bytes that get submitted later:

```bash
./compile.py james-and-the-biscuits --root .                  # every frame, flux1dev
./compile.py james-and-the-biscuits --root . --model hidream --model flux1krea
./compile.py james-and-the-biscuits --root . --frame 03       # one frame
./compile.py james-and-the-biscuits --root . --check          # recompile and diff, write nothing
```

Compiled prompts are creative output, not machine metadata: the sync timer will
not commit them, and `status.py` reports them as drift until you do. That is the
intended order — compile, read the diff, commit, then approve a gate against the
commit.

`--check` is the one to run before approving a gate. It proves the committed
prompts still match the text they claim to come from, and exits non-zero when
they don't. The example ships without compiled prompts, so there it reports them
all as missing until you compile.

Which models exist, and what each one refuses, lives in
[`dreamkit/adapters/`](dreamkit/adapters/). An adapter knows one engine's node
graph and its hard constraints — H3's `17k+5` length grid, WAN's 16-vs-48
channel split — and nothing about markdown, ComfyUI's API, or the ledgers.

## Rendering

`render.py` submits **committed prompt files byte for byte**. It does not
rebuild the workflow, so what runs is what was reviewed and gated:

```bash
./compile.py james-and-the-biscuits --root . --model flux1dev
./render.py james-and-the-biscuits --root . --phase test --model flux1dev --dry-run   # what would queue, and preflight
./render.py james-and-the-biscuits --root . --phase test --model flux1dev --frame 03
./render.py james-and-the-biscuits --root . --reconcile   # close out jobs a crash abandoned
```

Every run that is not a dry run rewrites `renders/index.html`: each frame's text
beside every take of it, newest first. `./render.py <project> --index` rebuilds
only the page, for example after copying `renders/` from the render host.

As shipped, the third command is refused: the example has no gate, and
`examples/` is not a git repo of its own. To render it, copy the project into a
collection, commit and push it, and write its gate.

Preflight runs first and refuses on any failure. `--no-preflight` overrides it
and writes `"preflight": "overridden"` into the ledger row, because an override
nobody can see later is worse than no override.

**A job is recorded before it can go wrong.** The `queued` row is appended the
moment ComfyUI returns a prompt_id — not when the render finishes — so a crash
mid-render leaves a `running` job on disk instead of nothing at all. Which
means:

- stopping the watcher (Ctrl-C, `--timeout`) does **not** stop the render; the
  job stays `running` in the ledger and says why it was left there;
- `--reconcile` finds jobs whose watcher never came back, closes them against
  `/history`, and downloads outputs the crashed run never collected;
- a job the server has never heard of and is not queued is recorded as
  `cancelled` rather than left active forever.

## Sync

`sync.py` commits and pushes machine-written metadata for every collection, and
runs on a timer on the render host:

```bash
./sync.py --dry-run     # report only; never touches the index
./sync.py               # commit metadata, pull --rebase, push
```

It commits ledgers and generated manifests only. Creative text is reported and
left alone, so nobody finds their frame edits committed under a robot's message.
Failures are recorded to `.sync-status` in the collection and surfaced by
`status.py`, so a broken sync does not go unnoticed.

Install the timer on the render host:

```bash
mkdir -p ~/.config/systemd/user
cp ~/dreams/toolkit/systemd/dreams-sync.* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now dreams-sync.timer
loginctl enable-linger        # so it runs without a login session
```

`*.jsonl` files carry `merge=union` (see a collection's `.gitattributes`).
Append-only alone does **not** make a file conflict-free — two machines
appending at EOF conflict without it. Readers tolerate duplicate and
out-of-order lines as a result.

## The gate

A project is safe to spend GPU hours on when its gate says so. The gate lives in
`state.yaml`, names an approved commit, and goes stale by itself when the gated
text changes:

```yaml
gate:
  cleared_for: final
  approved_commit: a1b2c3d
  approved_by: alex
  approved_at: 2026-08-08
```

Only a human writes a gate. See [`schemas/README.md`](schemas/README.md) for the
full semantics, including why an unpushed approval does not count.

## Privacy

The boundary is **what is cloned on a machine**, not what the tooling filters.
`private` is never cloned on a laptop. `status.py` fails closed on top of that,
showing only `open` collections by default.

Note that ComfyUI itself is outside this boundary: a running job's prompt is
visible to anyone on the LAN at `:8188`, and outputs land in a shared directory.
Accepted for now; revisit if it matters.

## Layout

```
status.py             # the entrypoint — read-only
preflight.py          # refuses a long job unless everything checks out
compile.py            # frames + config + cast → prompts/
render.py             # submit compiled prompts; ledger-first; --reconcile
sync.py               # commit + push machine-written metadata (timer on render host)
model_profiles.yaml   # per-model memory, version, and file requirements
systemd/              # dreams-sync.service + .timer
schemas/README.md     # the four state files and their semantics
dreamkit/
├── collections.py    # discovery, the visibility filter, project lookup
├── project.py        # state.yaml, frames, manifest, gate resolution
├── gitstate.py       # dirty/ahead/behind + the human/machine file split
├── jobs.py           # the append-only job ledger
├── frames.py         # frames + config + cast → prompt text
├── render.py         # submit / watch / reconcile; writes both ledgers
├── comfy.py          # the ComfyUI HTTP surface (queue read is advisory)
├── yamlio.py         # YAML loading
└── adapters/         # one module per engine family
    ├── flux.py       # flux1dev, flux1krea, flux2dev, zimage, hidream
    ├── wan.py        # wan22_ti2v_5b, wan22_i2v_14b
    └── minimax.py    # minimax_h3
```

### Requirements

The toolkit needs Python 3.10+ and PyYAML. The example's film also needs numpy,
Pillow ([`requirements.txt`](requirements.txt)), ffmpeg, Cargo and Blender 5.3
(the portable build from blender.org; put `blender` on `PATH` or set
`$BLENDER`). Developed and tested on Linux. Generating the sounds needs a
ComfyUI server and more; see the example's README.

### Adding a model

Subclass `Adapter` in the right module, set `name` / `kind` / `profile` /
`default_steps`, implement `build(spec)`, and add it to that module's
`ADAPTERS` list. Put anything the model will fail on into `validate` — a
refusal costs a second, an OOM costs two hours. Add a matching entry to
`model_profiles.yaml` so preflight can check memory and file sizes, and leave
`verified = False` until a render has actually completed with that graph.

## Not yet built

- viewer, as a reader of `manifest.jsonl`
