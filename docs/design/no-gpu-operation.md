# Design: operating the toolkit without a local GPU

**Status:** proposed 2026-12-17; first steps built 2026-12-19 (see "Progress" at the end). The rest is not built. Written from the skill
text plus a read of `preflight.py`, `render.py` and `dreamkit/comfy.py`.
**Audience:** someone with a frontier-model subscription (Claude Code) and an
ordinary computer, who wants this workflow without owning a GPU host.

## Why this is mostly a packaging problem

The pipeline is text in git, plus an HTTP call to a ComfyUI server. Only the
last step needs a GPU, and it already talks to the GPU over a URL. So the
question is where that server lives, not whether the process works.

## What needs no GPU

| Part | Notes |
|---|---|
| Concept, config, frames, cast (`dream-draft`) | Markdown and YAML. The frontier model does the work. |
| `status.py`, `compile.py`, gates, sync | CPU scripts. |
| 3D blockout films (Blender, headless) | Cycles or EEVEE on CPU is slower but works; blockouts are simple geometry. A blockout film is a finished product on its own. |
| Interactive three.js scenes | Run in a browser. |
| Motion search and clip classification | Catalogue lookups. |
| Video of a person to motion | Pose estimation on CPU is slow but fine for short clips. |
| Whisper transcription | Small models run acceptably on CPU. |

## What benefits from generative models

| Part | Needs | Notes |
|---|---|---|
| Stills (Flux, HiDream, edit models) | GPU or large unified memory | Keyframes from a blockout camera also land here. |
| Video (WAN 2.2, LTX, Kandinsky, H3) | The most memory; H3's budget is 108 GB | The best blockout route: styled keyframe, then WAN Fun Control driven by the depth film. Blender stays local, only styling is generative. |
| Speech (Chatterbox, Maya1) | Small GPU | Hosted TTS is the easy substitute. |

## Tiers

1. **Laptop only.** Draft, compile and blockout. No spend beyond the
   subscription. Already works.
2. **Laptop plus hosted APIs** (fal, Replicate and similar) for stills, keyframes
   and clips. Cheapest to start, no setup, pay per output. Limited to the
   provider's models, so our model-specific findings do not transfer and the
   project-frames bake-off applies again.
3. **Laptop plus a rented GPU running ComfyUI.** Our graphs work unchanged. Needs
   a persistent volume for weights (tens to hundreds of GB; an ephemeral pod
   re-downloads them every time). The biggest video models need a
   large-memory card.
4. **Own hardware**, which is what we run. An Apple Silicon Mac with a lot of
   unified memory is the nearest equivalent, slower, and some graphs and models
   may need changes.

## What the code already allows

- **The server is a URL.** `render.py` and `preflight.py` take `--comfyui`, so
  tier 3 needs no code to point at a rented pod.
- **Outputs come back over HTTP.** `comfy.fetch` downloads from `/view`, so the
  bytes land on the machine running `render.py`, not on the server. This
  matters for tier 3: the ledger and `renders/` stay together, and the
  "row exists, file lives on another host" problem does not arise.
- **The size check degrades gracefully.** With `--ssh-host ""`,
  `check_model_files` still verifies the files are visible to ComfyUI and
  returns WARN for "size unverified".

## What does not work yet

1. **Hardcoded defaults** (fixed 2026-12-19, `dreamkit/config.py`). `comfy.DEFAULT_URL` was one machine's LAN address, and
   `--ssh-host` and `--models-dir` defaulted to that machine's values. A newcomer must pass flags on
   every call, and a wrong default fails confusingly. These belong in a
   per-user config or environment variable, with no default host.
2. **The partial-download check needs SSH.** On a rented pod the user may have
   SSH, but a managed ComfyUI service often has none. Without it the check is
   WARN-only, which is the failure it exists to prevent. A remote-friendly
   alternative would be a tiny size-reporting endpoint or a ComfyUI custom node.
   Unverified: whether the memory check reads only `/system_stats`, which a
   remote server also provides, or anything host-local. Read
   `check_memory` before relying on it.
3. **Memory budgets describe our machine.** `model_profiles.yaml` `requires_gb`
   is checked against the host's free memory. On a rented pod that is
   meaningful but a different number, so budgets need to be per target, not
   global. Per the skill, never lower a budget to get past a refusal.
4. **No adapter for hosted APIs.** `dreamkit/adapters/` has `flux`, `minimax`,
   `wan`. A hosted service has no workflow JSON, no `/queue` and no `/history`,
   so it needs its own submit/poll/fetch path beside `comfy.py`, not just
   another adapter. The committed-prompt rule must still hold: the compiled
   request body is what gets sent, byte for byte.
5. **Cost is the new gate concern.** Today the gate guards GPU hours and the
   preflight guards memory. With paid APIs or an hourly pod, the gate also
   guards money. Proposal: an optional `budget:` in `state.yaml` (human-owned,
   like the gate), checked in `--dry-run` against a per-model price table, with
   `--dry-run` showing the estimated spend. Prices change, so the table is
   user-maintained and carries a date.
6. **Idle-pod cost.** A rented GPU bills while idle. Preflight cannot fix that,
   but `render.py` could print "stop the pod" when a queue drains, and the docs
   should say so.
7. **Skills carry our infrastructure.** Hosts, IPs, collection names and private
   notes appear in the skills and memory. A distributable version needs these
   stripped. `public-release-prep` is the likely route.
8. **Privacy.** A hosted API sees the prompt and the keyframes. The README
   already notes ComfyUI's LAN visibility; the same caution applies, more
   strongly. A `private` collection should refuse hosted targets unless the
   human opts in.

## Proposed work, in order

1. Move the URL, ssh-host and models-dir defaults to a user config; no baked-in
   host. Smallest change, unblocks tier 3 and removes a trap for everyone.
2. Write a "no GPU" guide covering tiers 1 to 3, and test tier 1 end to end on a
   machine with no GPU (Blender CPU timings for a blockout film included).
3. Rented-pod recipe: a ComfyUI image, a persistent volume, the model list from
   `model_profiles.yaml`, and a measured cost for one picture-book run.
4. Per-target memory budgets and a remote-safe model-file check.
5. Hosted-API backend, starting with one image provider, with the committed
   request body and a `budget:` estimate in `--dry-run`.
6. Strip the infrastructure specifics out of the skills for a shareable copy.

## Open questions

- Is tier 2 worth building, or is a rented pod (tier 3) enough, given that it
  keeps one code path? The cost is a second backend to maintain.
- Do we want the toolkit to know about any provider, or is that a plugin? See
  `collections-and-plugins.md`.
- How much of the model-selection knowledge in a ComfyUI skill transfers to
  someone who cannot run those models?

## Progress

- **Done 2026-12-19:** host, ssh host and models directory come from
  `~/.config/dreams/config.yaml` or `DREAMS_*` variables, defaulting to
  `127.0.0.1` (the first item of "Proposed work").
- **The worked example needs no GPU.** `examples/james-and-the-biscuits` is a
  75-second film built from code: Blender builds the shapes and the rigged cat,
  and a small Rust rasterizer draws the picture, on the CPU. Only its sound used
  generative models, and the repo ships the scripts, not the audio. This is the
  tier-1 proof, and a full render from a clean copy of the repo is how to check it.
- **Still open:** per-target memory budgets, a remote-safe model-file check, a
  hosted-API backend and a spend budget in the gate.
