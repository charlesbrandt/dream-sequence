# Releasing your own work as open source

Read before publishing a toolkit, a collection or a project that grew up in
private. Distilled from releasing this one (2026-12). The short version: the
tooling is rarely the leak; your notes, logs and examples are.

## What leaked, and where

A years-of-private-use repo carries your setup in more places than anyone
remembers. In this one, nearly all of it was **text in skills, design docs and
logs**, not code: hostnames and LAN addresses, home and mount paths, agent and
machine nicknames, project names used as worked examples, and a running ops
log. The code had one hardcoded server address and a few comments. Look in this
order: code defaults, skills and references, design docs, example projects,
fixtures and data files (a motion capture of a real person was the one binary).

## Settings live outside the repo

- Put the server URL, ssh host and model directory in a per-user file
  (`~/.config/dreams/config.yaml`, read by `dreamkit/config.py`) with env
  overrides, and ship a default that names no host (`127.0.0.1`).
- Keep what identifies *you* (names, machine names) in a patterns file outside
  the repo too, for example `~/.config/dreams/hygiene_local.py`. A gitignored file
  inside the repo can still be force-added, and git worktrees do not receive
  ignored files, so a check run from a worktree silently passes.
- Split each skill the same way: a generic one that ships, and a private
  `<name>-ops` skill with hosts, collections, project notes and the export
  script. Never put the private skill in the repo.

## Check by machine, then read

`check_hygiene.py` ships generic patterns (private addresses, home and mount
paths, emails, ssh remotes) and loads personal ones from the local file. Run it
over the working tree and again over the export. It cannot see meaning, so also
read: which project names appear as examples, which docs are really logs, which
files cite a private tool or skill by name. Replace private skills with "your own
ComfyUI notes" style wording rather than leaving a dead pointer.

## Export fresh, from the cleaned HEAD

- Default to a new repo with a few milestone commits, built by a script that copies
  files from the current cleaned tree, never replaying old snapshots. Keep the
  private repo; nothing is lost. State in the README that the history is curated.
- Keep an explicit exclude list in the script: ops logs, incident write-ups that
  name hosts, data of real people, notes that depend on private code, and
  surveys of other products. Remove their rows from any index at the same time.
- Make public-only variants (a collection file with no remote or delivery
  policy) **at export time**. Editing the live collection to make it "public"
  broke its own remote once.
- Copy the example's working tree only when you mean to: uncommitted edits go
  with it.

## Prove the export, not the original

1. Diff the two file lists: only intended exclusions and additions.
2. Run the tests and the checker inside the export.
3. Render the example from a scratch copy of the export, with caches absent, by a
   separate worker if you can. This catches files that only existed in the private
   tree. Anything that was only true on your machine shows up here.

## Choose, then say it

- Pick the licence with the owner; fill the copyright line in the appendix and
  leave the rest of the text unchanged. A NOTICE file is not required unless an
  upstream work has one.
- Decide which repo is authoritative *before* the push, and write it down. The
  usual failure is working in the public clone and never porting changes back.
  Making the public repo authoritative and archiving the private one avoids it.
- Hosting heavy outputs (a film) outside git and linking them is fine; ship the
  code that rebuilds them. Check a generated asset's terms before shipping the
  asset, and ship only the scripts if unsure.
- The push to a public remote is the one step that cannot be taken back. Summarise
  what ships (file list, commit count, test and checker results) and wait for a
  clear yes.

## Working in a shared tree

- When others have uncommitted edits in the same collection, commit only your
  paths (`git commit -- path`), and never `git add -A` over a directory that may
  hold someone else's untracked file.
- Moving a project between collections is a copy plus a commit on each side;
  `renders/` is gitignored and does not travel, and a gate reads `BROKEN` until
  re-approved. See the README.
